from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django.conf import settings
from django.db.models import Count
from django.utils import timezone
from rest_framework.exceptions import AuthenticationFailed, NotFound

from apps.agent.models import AgentRun, AgentRunStatus, AgentSession, AgentSessionStatus
from apps.agent.services import AgentRunService, AgentSessionService
from apps.agent.tools import AgentToolCatalogService
from apps.journey.models import (
    BaggagePurchase,
    BaggagePurchaseStatus,
    CheckinRecord,
    CheckinStatus,
    SeatAssignment,
    SeatAssignmentStatus,
)
from apps.journey.serializers import BaggagePurchaseSerializer, CheckinRecordSerializer, SeatAssignmentSerializer
from apps.member.models import Member, Passenger
from apps.ops.models import OpsRole, OpsUser
from apps.orders.models import Order, OrderStatus, OrderTicket, PaymentRecord, PaymentStatus, TicketStatus
from apps.orders.serializers import PaymentRecordSerializer
from apps.orders.services import OrderQueryService
from apps.pricing.models import PricingModelArtifact, PricingModelStatus
from apps.pricing.serializers import PricingModelArtifactSerializer
from apps.pricing.services import PricingInferenceService, PricingModelRegistryService, PricingModelTrainingService
from apps.servicing.models import FareRuleProfile, FeeMode, ServiceRecord, ServiceStatus, ServiceType
from apps.servicing.serializers import FareRuleProfileSerializer, ServiceRecordSerializer
from apps.supply.models import Aircraft, Airport, CabinClass, Flight, FlightInstance, Route, SeatLayout
from core.metrics import collect_runtime_snapshots
from core.ops_auth import create_ops_token


@dataclass(frozen=True)
class CountRow:
    key: str
    label: str
    value: int


class OpsAuthService:
    @staticmethod
    def ensure_default_superadmin() -> OpsUser:
        existing = OpsUser.objects.order_by("id").first()
        if existing is not None:
            return existing

        user = OpsUser(
            username=getattr(settings, "OPS_DEFAULT_ADMIN_USERNAME", "admin"),
            display_name=getattr(settings, "OPS_DEFAULT_ADMIN_DISPLAY_NAME", "运营管理员"),
            role=OpsRole.SUPERADMIN,
            is_active=True,
        )
        user.set_password(getattr(settings, "OPS_DEFAULT_ADMIN_PASSWORD", "admin123"))
        user.save()
        return user

    @classmethod
    def login(cls, *, username: str, password: str) -> dict[str, Any]:
        cls.ensure_default_superadmin()
        try:
            user = OpsUser.objects.get(username=username)
        except OpsUser.DoesNotExist as exc:
            raise AuthenticationFailed("管理员账号不存在") from exc

        if not user.is_active:
            raise AuthenticationFailed("管理员账号已停用")
        if not user.check_password(password):
            raise AuthenticationFailed("用户名或密码错误")

        user.last_login_at = timezone.now()
        user.save(update_fields=["last_login_at", "updated_at"])
        return {
            "user": OpsSerializer.user(user),
            "token": create_ops_token(user_id=user.id, username=user.username, role=user.role),
        }


class OpsSerializer:
    @staticmethod
    def user(user: OpsUser) -> dict[str, Any]:
        return {
            "id": user.id,
            "username": user.username,
            "display_name": user.display_name or user.username,
            "role": user.role,
            "role_display": user.get_role_display(),
            "is_active": user.is_active,
            "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
        }

    @staticmethod
    def count_rows(mapping: dict[str, int], labels: dict[str, str] | None = None) -> list[dict[str, Any]]:
        labels = labels or {}
        return [{"key": key, "label": labels.get(key, key), "value": value} for key, value in mapping.items()]

    @staticmethod
    def order(order: Order) -> dict[str, Any]:
        summary = OrderQueryService.serialize_summary(order)
        return {
            "order_no": order.order_no,
            "status": order.status,
            "status_display": order.get_status_display(),
            "member": {
                "id": order.member_id,
                "mobile": order.member.mobile,
            },
            "display": summary.get("display") or {},
            "available_actions": summary.get("available_actions") or {},
            "service_records": summary.get("service_records") or [],
            "currency": order.currency,
            "total_amount": str(order.total_amount),
            "created_at": order.created_at.isoformat() if order.created_at else None,
            "ticketed_at": order.ticketed_at.isoformat() if order.ticketed_at else None,
            "payment_status": getattr(getattr(order, "payment", None), "status", None),
            "payment_status_display": getattr(getattr(order, "payment", None), "get_status_display", lambda: "")(),
            "booking_reference": order.booking_reference,
        }

    @staticmethod
    def order_page(queryset, *, limit: int = 20) -> dict[str, Any]:
        items = [OpsSerializer.order(order) for order in queryset[:limit]]
        return {"items": items, "total": queryset.count(), "limit": limit}


class OpsOverviewService:
    @staticmethod
    def _count_by(queryset, field_name: str) -> dict[str, int]:
        return {row[field_name]: int(row["count"]) for row in queryset.values(field_name).annotate(count=Count("id"))}

    @classmethod
    def dashboard_summary(cls) -> dict[str, Any]:
        recent_orders_qs = OrderQueryService.base_queryset()
        recent_services_qs = ServiceRecord.objects.select_related("order", "target_order").order_by("-created_at")[:6]
        recent_checkins_qs = CheckinRecord.objects.select_related("order", "order_passenger", "seat_assignment__seat_layout").order_by("-checked_in_at")[:6]

        active_pricing = PricingModelRegistryService.get_active_model(model_key="offer_multiplier")
        cards = [
            {"title": "会员数", "value": Member.objects.count(), "subtitle": "已注册旅客账户", "href": "/ops/dashboard"},
            {"title": "订单总量", "value": Order.objects.count(), "subtitle": "含待支付/已出票/退改签历史", "href": "/ops/commerce/orders"},
            {"title": "服务记录", "value": ServiceRecord.objects.count(), "subtitle": "退款与改签服务单", "href": "/ops/service/fare-rules"},
            {"title": "值机记录", "value": CheckinRecord.objects.count(), "subtitle": "Journey 在线值机累计", "href": "/ops/journey/overview"},
            {"title": "Agent Runs", "value": AgentRun.objects.count(), "subtitle": "AI Agent 调度历史", "href": "/ops/agent/overview"},
            {"title": "活跃定价模型", "value": active_pricing.version if active_pricing else "RULE_V1", "subtitle": "当前 Offer 引擎版本", "href": "/ops/pricing/models"},
        ]
        return {
            "cards": cards,
            "order_status_counts": cls._count_by(Order.objects.all(), "status"),
            "payment_status_counts": cls._count_by(PaymentRecord.objects.all(), "status"),
            "service_type_counts": cls._count_by(ServiceRecord.objects.all(), "service_type"),
            "recent_orders": [OpsSerializer.order(order) for order in recent_orders_qs[:8]],
            "recent_services": ServiceRecordSerializer(recent_services_qs, many=True).data,
            "recent_checkins": CheckinRecordSerializer(recent_checkins_qs, many=True).data,
            "shortcuts": [
                {"title": "基础数据", "description": "机场 / 航线 / 航班实例", "href": "/ops/base/overview"},
                {"title": "交易运营", "description": "订单 / 支付 / 持仓库存", "href": "/ops/commerce/orders"},
                {"title": "定价中台", "description": "模型查看与激活", "href": "/ops/pricing/models"},
                {"title": "Agent 运行态", "description": "会话与 Run 审计", "href": "/ops/agent/overview"},
            ],
        }

    @staticmethod
    def base_overview() -> dict[str, Any]:
        stats = {
            "airport_count": Airport.objects.count(),
            "route_count": Route.objects.count(),
            "flight_count": Flight.objects.count(),
            "flight_instance_count": FlightInstance.objects.count(),
            "aircraft_count": Aircraft.objects.count(),
            "seat_layout_count": SeatLayout.objects.count(),
            "passenger_count": Passenger.objects.count(),
        }
        routes = list(Route.objects.select_related("origin", "destination").order_by("origin__iata_code", "destination__iata_code")[:12])
        flights = list(Flight.objects.select_related("route", "route__origin", "route__destination", "aircraft").order_by("airline_code", "flight_no")[:12])
        instances = list(FlightInstance.objects.select_related("flight", "flight__route", "flight__route__origin", "flight__route__destination").order_by("-departure_date")[:12])
        return {
            "stats": stats,
            "airports": [
                {
                    "id": airport.id,
                    "iata_code": airport.iata_code,
                    "name": airport.name,
                    "city": airport.city,
                    "country": airport.country,
                    "timezone": airport.timezone,
                }
                for airport in Airport.objects.order_by("iata_code")[:16]
            ],
            "routes": [
                {
                    "id": route.id,
                    "display": f"{route.origin.iata_code} → {route.destination.iata_code}",
                    "distance_km": route.distance_km,
                    "market_multiplier": str(route.market_multiplier),
                    "directional_bias_multiplier": str(route.directional_bias_multiplier),
                    "active": route.active,
                }
                for route in routes
            ],
            "flights": [
                {
                    "id": flight.id,
                    "display": f"{flight.airline_code}{flight.flight_no}",
                    "route": f"{flight.route.origin.iata_code} → {flight.route.destination.iata_code}",
                    "aircraft": flight.aircraft.code,
                    "scheduled_departure_time": str(flight.scheduled_departure_time),
                    "scheduled_arrival_time": str(flight.scheduled_arrival_time),
                    "days_of_week": flight.days_of_week,
                    "active": flight.active,
                }
                for flight in flights
            ],
            "flight_instances": [
                {
                    "id": instance.id,
                    "flight_display": f"{instance.flight.airline_code}{instance.flight.flight_no}",
                    "route": f"{instance.flight.route.origin.iata_code} → {instance.flight.route.destination.iata_code}",
                    "departure_date": str(instance.departure_date),
                    "status": instance.status,
                }
                for instance in instances
            ],
        }

    @classmethod
    def commerce_overview(cls, *, status: str | None = None, keyword: str | None = None) -> dict[str, Any]:
        queryset = OrderQueryService.base_queryset()
        if status:
            queryset = queryset.filter(status=status)
        if keyword:
            queryset = queryset.filter(order_no__icontains=keyword)
        payments = PaymentRecord.objects.select_related("order").order_by("-updated_at")[:12]
        return {
            "stats": {
                "order_count": Order.objects.count(),
                "pending_payment_count": Order.objects.filter(status=OrderStatus.PENDING_PAYMENT).count(),
                "ticketed_count": Order.objects.filter(status=OrderStatus.TICKETED).count(),
                "refunded_count": Order.objects.filter(status=OrderStatus.REFUNDED).count(),
                "payment_success_count": PaymentRecord.objects.filter(status=PaymentStatus.SUCCEEDED).count(),
            },
            "order_status_counts": cls._count_by(Order.objects.all(), "status"),
            "payment_status_counts": cls._count_by(PaymentRecord.objects.all(), "status"),
            "orders": OpsSerializer.order_page(queryset, limit=24),
            "recent_payments": PaymentRecordSerializer(payments, many=True).data,
            "filters": {
                "status": status or "",
                "keyword": keyword or "",
                "status_options": [{"value": value, "label": label} for value, label in OrderStatus.choices],
            },
        }

    @classmethod
    def service_overview(cls) -> dict[str, Any]:
        profiles = FareRuleProfile.objects.select_related("route", "route__origin", "route__destination").order_by("active", "priority", "code")[:20]
        services = ServiceRecord.objects.select_related("order", "target_order").order_by("-created_at")[:20]
        return {
            "stats": {
                "fare_rule_profile_count": FareRuleProfile.objects.count(),
                "active_profile_count": FareRuleProfile.objects.filter(active=True).count(),
                "service_record_count": ServiceRecord.objects.count(),
                "refund_count": ServiceRecord.objects.filter(service_type=ServiceType.REFUND).count(),
                "change_count": ServiceRecord.objects.filter(service_type=ServiceType.CHANGE).count(),
            },
            "service_status_counts": cls._count_by(ServiceRecord.objects.all(), "status"),
            "fare_rule_profiles": FareRuleProfileSerializer(profiles, many=True).data,
            "recent_services": ServiceRecordSerializer(services, many=True).data,
        }

    @classmethod
    def journey_overview(cls) -> dict[str, Any]:
        seats = SeatAssignment.objects.select_related("order", "order_ticket", "order_passenger", "seat_layout").order_by("-assigned_at")[:20]
        checkins = CheckinRecord.objects.select_related("order", "order_ticket", "order_passenger", "seat_assignment__seat_layout").order_by("-checked_in_at")[:20]
        baggage = BaggagePurchase.objects.select_related("order", "order_passenger").order_by("-purchased_at")[:20]
        return {
            "stats": {
                "active_seat_assignments": SeatAssignment.objects.filter(status=SeatAssignmentStatus.ACTIVE).count(),
                "checkin_count": CheckinRecord.objects.filter(status=CheckinStatus.CHECKED_IN).count(),
                "baggage_purchase_count": BaggagePurchase.objects.filter(status=BaggagePurchaseStatus.PURCHASED).count(),
                "boarding_pass_count": CheckinRecord.objects.count(),
            },
            "recent_seats": SeatAssignmentSerializer(seats, many=True).data,
            "recent_checkins": CheckinRecordSerializer(checkins, many=True).data,
            "recent_baggage": BaggagePurchaseSerializer(baggage, many=True).data,
        }

    @classmethod
    def pricing_overview(cls) -> dict[str, Any]:
        active = PricingModelRegistryService.get_active_model(model_key="offer_multiplier")
        models = PricingModelArtifact.objects.order_by("-trained_at", "-created_at")[:20]
        routes = Route.objects.select_related("origin", "destination").order_by("origin__iata_code", "destination__iata_code")[:12]
        preview_samples = []
        sample_instances = list(
            FlightInstance.objects.select_related("flight", "flight__route", "flight__route__origin", "flight__route__destination")
            .order_by("departure_date", "id")[:6]
        )
        for instance in sample_instances:
            preview_samples.append(
                {
                    "label": f"{instance.flight.route.origin.iata_code} → {instance.flight.route.destination.iata_code} · {instance.flight.airline_code}{instance.flight.flight_no} · {instance.departure_date}",
                    "payload": {
                        "flight_instance_id": instance.id,
                        "cabin_class": "ECONOMY",
                        "adult_count": 1,
                        "child_count": 0,
                        "infant_count": 0,
                        "checked_baggage_pieces": 0,
                        "include_seat_selection": False,
                    },
                }
            )
        return {
            "stats": {
                "model_count": PricingModelArtifact.objects.count(),
                "active_model": active.version if active else None,
                "active_model_algorithm": active.algorithm if active else None,
                "route_count": Route.objects.count(),
            },
            "active_model": PricingModelArtifactSerializer(active).data if active else None,
            "models": PricingModelArtifactSerializer(models, many=True).data,
            "route_samples": [
                {
                    "id": route.id,
                    "display": f"{route.origin.iata_code} → {route.destination.iata_code}",
                    "market_multiplier": str(route.market_multiplier),
                    "directional_bias_multiplier": str(route.directional_bias_multiplier),
                    "weekend_multiplier": str(route.weekend_multiplier),
                    "base_fare_per_km": str(route.base_fare_per_km),
                }
                for route in routes
            ],
            "preview_samples": preview_samples,
        }

    @staticmethod
    def train_pricing_model(*, params: dict[str, Any]) -> dict[str, Any]:
        result = PricingModelTrainingService.train(**params)
        return {
            "artifact": PricingModelArtifactSerializer(result["artifact"]).data,
            "metrics": result["metrics"],
            "training_summary": result["training_summary"],
            "artifact_path": result["artifact_path"],
            "dataset_path": result["dataset_path"],
        }

    @staticmethod
    def activate_pricing_model(*, version: str) -> dict[str, Any]:
        artifact = PricingModelRegistryService.activate(version=version)
        return PricingModelArtifactSerializer(artifact).data

    @staticmethod
    def pricing_preview(*, params: dict[str, Any]) -> dict[str, Any]:
        return PricingInferenceService.preview_offer_context(params=params)

    @classmethod
    def agent_overview(cls) -> dict[str, Any]:
        sessions = AgentSession.objects.order_by("-updated_at")[:15]
        runs = AgentRun.objects.select_related("session", "member").order_by("-created_at")[:20]
        return {
            "stats": {
                "tool_count": len(AgentToolCatalogService.list_descriptors()),
                "session_count": AgentSession.objects.count(),
                "run_count": AgentRun.objects.count(),
                "pending_confirmation_count": AgentRun.objects.filter(status=AgentRunStatus.PENDING_CONFIRMATION).count(),
            },
            "tools": AgentToolCatalogService.list_descriptors(),
            "recent_sessions": [AgentSessionService.serialize(session) for session in sessions],
            "recent_runs": [AgentRunService.serialize_run(run) for run in runs],
        }



    @staticmethod
    def _timeline_row(*, key: str, label: str, value) -> dict[str, Any]:
        return {
            "key": key,
            "label": label,
            "at": value.isoformat() if value else None,
            "completed": bool(value),
        }

    @staticmethod
    def _order_brief(order: Order | None) -> dict[str, Any] | None:
        if order is None:
            return None
        return {
            "order_no": order.order_no,
            "status": order.status,
            "status_display": order.get_status_display(),
            "booking_reference": order.booking_reference,
            "currency": order.currency,
            "total_amount": str(order.total_amount),
        }

    @classmethod
    def order_detail(cls, *, order_no: str) -> dict[str, Any]:
        try:
            order = OrderQueryService.base_queryset().get(order_no=order_no)
        except Order.DoesNotExist as exc:
            raise NotFound("order not found") from exc

        summary = OrderQueryService.serialize_summary(order)
        journey = None
        try:
            from apps.journey.services import JourneyQueryService

            if summary.get("available_actions", {}).get("can_enter_journey"):
                journey = JourneyQueryService.overview_for_order(order=order)
        except Exception:
            journey = None

        derived_orders = [cls._order_brief(item) for item in order.derived_orders.order_by("-created_at")[:5]]
        timeline = [
            cls._timeline_row(key="created", label="订单创建", value=order.created_at),
            cls._timeline_row(key="paid", label="支付完成", value=order.payment_succeeded_at),
            cls._timeline_row(key="inventory", label="库存确认", value=order.inventory_confirmed_at),
            cls._timeline_row(key="ticketing", label="出票开始", value=order.ticketing_started_at),
            cls._timeline_row(key="ticketed", label="出票完成", value=order.ticketed_at),
        ]

        return {
            **summary,
            "member": {
                "id": order.member_id,
                "mobile": order.member.mobile,
            },
            "journey": journey,
            "payment": PaymentRecordSerializer(getattr(order, "payment", None)).data if getattr(order, "payment", None) else None,
            "source_order": cls._order_brief(order.source_order),
            "derived_orders": [item for item in derived_orders if item],
            "timeline": timeline,
        }

    @classmethod
    def fare_rule_meta(cls) -> dict[str, Any]:
        return {
            "cabin_class_options": [{"value": value, "label": label} for value, label in CabinClass.choices],
            "fee_mode_options": [{"value": value, "label": label} for value, label in FeeMode.choices],
            "route_options": [
                {
                    "id": route.id,
                    "label": f"{route.origin.iata_code} → {route.destination.iata_code}",
                }
                for route in Route.objects.select_related("origin", "destination").order_by("origin__iata_code", "destination__iata_code")
            ],
        }

    @classmethod
    def service_record_detail(cls, *, service_no: str) -> dict[str, Any]:
        try:
            record = ServiceRecord.objects.select_related("order", "target_order", "member").get(service_no=service_no)
        except ServiceRecord.DoesNotExist as exc:
            raise NotFound("service record not found") from exc

        return {
            "service": ServiceRecordSerializer(record).data,
            "order": cls._order_brief(record.order),
            "target_order": cls._order_brief(record.target_order),
            "member": {
                "id": record.member_id,
                "mobile": record.member.mobile,
            },
        }

    @classmethod
    def observability_overview(cls, *, request_base_url: str) -> dict[str, Any]:
        runtime = collect_runtime_snapshots()
        metrics_path = (getattr(settings, "METRICS_PATH", "/metrics") or "/metrics")
        metrics_url = f"{request_base_url.rstrip('/')}{metrics_path if metrics_path.startswith('/') else '/' + metrics_path}"
        return {
            "links": [
                {"title": "应用指标 /metrics", "href": metrics_url, "description": "Prometheus scrape endpoint"},
                {"title": "Grafana", "href": getattr(settings, "OPS_GRAFANA_URL", "http://localhost:3000"), "description": "指标面板入口"},
                {"title": "Prometheus", "href": getattr(settings, "OPS_PROMETHEUS_URL", "http://localhost:9090"), "description": "时序数据查询"},
                {"title": "Locust", "href": getattr(settings, "OPS_LOCUST_URL", "http://localhost:8089"), "description": "压测控制台"},
                {"title": "Django Admin", "href": f"{request_base_url.rstrip('/')}/admin/", "description": "原生管理后台"},
            ],
            "runtime_metrics": runtime,
            "business_snapshot": {
                "orders": cls._count_by(Order.objects.all(), "status"),
                "tickets": cls._count_by(OrderTicket.objects.all(), "status"),
                "services": cls._count_by(ServiceRecord.objects.all(), "service_type"),
                "pricing_models": cls._count_by(PricingModelArtifact.objects.all(), "status"),
            },
        }

    @classmethod
    def system_dev_lab(cls, *, request_base_url: str) -> dict[str, Any]:
        base = request_base_url.rstrip("/")
        return {
            "panels": [
                {
                    "title": "原始业务 API",
                    "items": [
                        {"label": "Home Landing", "href": f"{base}/business/api/v1/home/landing/"},
                        {
                            "label": "Flight Search (sample)",
                            "href": f"{base}/business/api/v1/search/flights/?origin=PVG&destination=HND&departure_date=2026-01-01&adult_count=1&child_count=0&infant_count=0&cabin_class=ECONOMY",
                        },
                        {"label": "Pricing Models", "href": f"{base}/business/api/v1/pricing/api/v1/pricing/models/"},
                        {
                            "label": "Pricing Preview (sample)",
                            "href": f"{base}/business/api/v1/pricing/api/v1/pricing/preview/?origin=PVG&destination=HND&departure_date=2026-01-01&adult_count=1&child_count=0&infant_count=0&cabin_class=ECONOMY",
                        },
                        {"label": "Agent Tools", "href": f"{base}/business/api/v1/agent/tools/"},
                    ],
                },
                {
                    "title": "运营 API",
                    "items": [
                        {"label": "Dashboard Summary", "href": f"{base}/ops/api/v1/dashboard/summary/"},
                        {"label": "Base Overview", "href": f"{base}/ops/api/v1/base/overview/"},
                        {"label": "Commerce Overview", "href": f"{base}/ops/api/v1/commerce/overview/"},
                        {"label": "Observability", "href": f"{base}/ops/api/v1/observability/overview/"},
                    ],
                },
                {
                    "title": "系统入口",
                    "items": [
                        {"label": "客户端首页", "href": f"{base}/"},
                        {"label": "后台登录", "href": f"{base}/ops/login"},
                        {"label": "Django Admin", "href": f"{base}/admin/"},
                    ],
                },
            ]
        }
