# Airline Ticketing (Milestone 9) - Django + Vue + Redis + Postgres + LangChain/LangGraph + Prometheus/Grafana/Locust

这是当前已经推进到 **Milestone 9：全链路压测 + 监控 + 指标面板** 的项目工作树。

项目目标一直保持不变：
- 尽量兼容你提供的 Java 12306 教学项目的接口风格（统一响应 envelope、`token` 请求头）
- 逐步扩展成更贴近真实航司零售/订单/服务的机票系统
- 每个里程碑都保持“可启动、可联调、可展示”

---

## 本轮新增：客户端 + 后台运营端重构（进行中）

这一轮继续把前端从“联调面板”推进成**前台业务端 + 后台运营端**双壳结构：

新增的后台运营端页面：
- `/ops/login` 后台登录页
- `/ops/dashboard` 运营总览
- `/ops/base/overview` 基础数据页
- `/ops/commerce/orders` 交易与库存页
- `/ops/service/fare-rules` 服务保障页
- `/ops/journey/overview` Journey 运营页
- `/ops/pricing/models` 定价中台页
- `/ops/agent/overview` Agent 运营页
- `/ops/observability/overview` 监控运维页
- `/ops/system/dev-lab` 开发实验台

本轮同步补的后台专属接口：
- `POST /ops/api/v1/auth/login/`
- `GET /ops/api/v1/auth/me/`
- `GET /ops/api/v1/dashboard/summary/`
- `GET /ops/api/v1/base/overview/`
- `GET /ops/api/v1/commerce/overview/`
- `GET /ops/api/v1/service/overview/`
- `GET /ops/api/v1/journey/overview/`
- `GET /ops/api/v1/pricing/overview/`
- `POST /ops/api/v1/pricing/train/`
- `POST /ops/api/v1/pricing/models/<version>/activate/`
- `POST /ops/api/v1/pricing/preview/`
- `GET /ops/api/v1/agent/overview/`
- `GET /ops/api/v1/observability/overview/`
- `GET /ops/api/v1/system/dev-lab/`

后台默认演示账号：`admin / admin123`

另外，客户端 `/assistant` 也不再只是占位页，而是升级成了可直接走 **Agent session / run / confirm** 的会话界面。

---

## 本轮新增：客户端前端重构（进行中）

这一轮开始把前端从“单页面联调工作台”重构为真正的客户端业务前台。

已完成的客户端页面：
- `/` 首页（搜索 Hero + 热门航线 + 产品能力）
- `/search` 航班搜索页
- `/login` 登录页
- `/profile/passengers` 乘机人管理页
- `/booking/confirm` 确认预订页（报价 / Hold / 创建订单）
- `/booking/pay/:orderNo` 支付页
- `/orders` 订单列表页
- `/orders/:orderNo` 订单详情页
- `/orders/:orderNo/refund` 退票页
- `/orders/:orderNo/change` 改签页
- `/journey/:orderNo` Journey 总览页
- `/journey/:orderNo/seat` 选座页
- `/journey/:orderNo/baggage` 托运页
- `/journey/:orderNo/checkin` 值机页
- `/journey/:orderNo/boarding-pass` 登机牌页
- `/assistant` 智能助手入口页（本轮先做客户端入口占位）

本轮同步补的后端接口：
- `GET /business/api/v1/home/landing/`
- `GET /member/profile/summary`
- `GET /business/api/v1/orders/<order_no>/summary/`

前端技术上，这轮仍然保持 `Vue + Vite + Axios`，但已经按多页面业务视图拆分，不再把所有流程塞进单个 `App.vue`。

---

## 当前已经实现的核心链路

### 已打通主链路

```text
Search -> Offer -> Hold -> Order -> Payment -> Ticketing -> Servicing -> Journey -> Pricing ML V2 -> Agent
Metrics / Prometheus / Grafana / Locust cover the whole chain above
```

### 已实现里程碑总览

#### Milestone 0：项目骨架 + 基础设施
- Docker Compose：Postgres + Redis + Django + Celery worker + Celery beat
- Django Admin
- 统一响应体：`{ success, message, content }`
- Java demo 风格 token 鉴权（header=`token`）
- member / passenger 最小闭环

#### Milestone 1：航班搜索 + Redis 缓存
- `GET /business/api/v1/search/flights/`
- Redis / LocMem 双模式 cache-aside
- 版本号式缓存失效（供给数据变更自动 bump）
- 搜索热度信号累积

#### Milestone 2：Offer 报价（规则价 V1）
- `POST /business/api/v1/offers/quote/`
- `GET /business/api/v1/offers/<offer_id>/`
- 规则价因子：舱位、方向性偏置、提前购票、周末、高峰、库存紧张、搜索热度等
- Offer TTL + 票规快照

#### Milestone 3：Hold 锁座（舱位级库存锁）
- `POST /business/api/v1/holds/`
- `GET /business/api/v1/holds/<hold_id>/`
- `POST /business/api/v1/holds/<hold_id>/release/`
- Redis Lua 原子 hold / release / confirm
- 无 Redis 时回退到本地 cache + 进程内锁

#### Milestone 4：Order + Payment + 异步出票
- `POST /business/api/v1/orders/`
- `GET /business/api/v1/orders/`
- `GET /business/api/v1/orders/<order_no>/`
- `POST /business/api/v1/payments/intents/`
- `POST /business/api/v1/payments/webhook/`
- 订单幂等、支付幂等、Celery 异步出票

#### Milestone 5：退改签 + 票规
- FareRuleProfile 可配置
- refund / change quote + submit
- ServiceRecord 审计
- 改签会生成 derived order
- 已确认库存回收已接上

#### Milestone 6：值机 / 选座 / 托运
- seat map / seat select / seat release
- baggage quote / baggage purchase
- check-in eligibility / submit / boarding passes
- 与退改签联动：退改签会回收座位与行李状态

#### Milestone 7：动态定价模型 V2（本轮新增）
- 新增 `pricing` app
- 离线训练：训练数据生成 -> sklearn 模型训练 -> 模型注册 -> 激活
- 在线推理：Offer 报价时读取 active model，基于在线特征推理价格倍率
- 双轨结构：**有模型走 ML V2，无模型自动回退 RULE_V1**
- 支持 Demo 一键训练

#### Milestone 8：AI Agent 集成（本轮新增）
- 新增 `agent` app
- 将 Search / Offer / Hold / Order / Refund / Change / Check-in / Seat / Baggage / Pricing Preview 整理成 LangChain tools
- 使用 LangGraph 编排 `plan -> confirmation -> execute -> summarize` 工作流
- 交易/服务类动作默认进入待确认状态，确认后才真正执行
- 新增 Agent session / run / confirm 审计模型与接口

#### Milestone 9：全链路压测 + 监控 + 指标面板（本轮新增）
- 新增 `/metrics` Prometheus 暴露端点
- 为 HTTP、搜索、Offer、Hold、Order、Payment、Refund/Change、Journey、Pricing、Agent 增加低基数指标
- 新增 Prometheus + Grafana provisioning
- 新增 Locust 全链路压测脚本（Search / Offer / Hold / Order / Payment / Journey smoke）
- 新增最小 Grafana Dashboard（请求速率、P95、缓存命中、Active Holds、订单状态、Celery 队列等）

---

## Milestone 8 这轮具体实现了什么

### 新增后端模块：`backend/apps/agent/`

包含：
- `AgentSession` / `AgentRun`：会话与运行审计
- `AgentToolFactory`：把现有业务 service 包装成 LangChain tools
- `AgentPlanningService`：自然语言 / 显式 tool 双模规划
- `AgentWorkflowService`：LangGraph workflow（plan -> confirmation -> execute -> summarize）
- `AgentSessionService` / `AgentRunService`：会话与 run 生命周期管理

### 新增 API

- `GET /business/api/v1/agent/tools/`
- `GET /business/api/v1/agent/sessions/`
- `POST /business/api/v1/agent/sessions/`
- `GET /business/api/v1/agent/sessions/<session_id>/`
- `POST /business/api/v1/agent/sessions/<session_id>/runs/`
- `POST /business/api/v1/agent/sessions/<session_id>/runs/<run_id>/confirm/`

### 当前已接入的 tools

- `search_flights`
- `quote_offer`
- `create_hold`
- `create_order`
- `create_payment_intent`
- `submit_payment_webhook`
- `refund_quote` / `refund_submit`
- `change_quote` / `change_submit`
- `journey_overview`
- `seat_map` / `seat_select` / `seat_release`
- `baggage_quote` / `baggage_purchase`
- `checkin_eligibility` / `checkin_submit`
- `boarding_passes`
- `pricing_preview`

### 前端最小联调入口

- 新增 Agent 面板
- 支持 tools catalog / session list / run history 展示
- 支持自然语言执行、显式工具调用、待确认动作确认/取消
- 提供搜索 / 下单 / 退票 / Journey 示例填充

### 新增后端模块：`backend/apps/pricing/`

包含：
- `PricingModelArtifact`：模型注册表
- `PricingOnlineSignalService`：在线特征快照
- `PricingFeatureService`：特征拼装
- `PricingTrainingDatasetBuilder`：训练数据构造
- `PricingModelTrainingService`：离线训练与模型落盘
- `PricingInferenceService`：在线推理

### 新增 API

- `GET /business/api/v1/pricing/models/`
- `GET /business/api/v1/pricing/models/active/`
- `POST /business/api/v1/pricing/models/train/`
- `POST /business/api/v1/pricing/models/<version>/activate/`
- `POST /business/api/v1/pricing/preview/`

### 新增管理命令

```bash
python manage.py train_pricing_model --days-ahead 45 --samples-per-instance 24 --activate --include-order-history --ensure-future-instances
```

### Offer 链路的变化

当前报价逻辑已经升级成：

1. 先计算 RULE_V1 基线倍率
2. 若存在 active pricing model：
   - 读取在线特征（搜索热度、held/confirmed、近 6h/24h 付费订单、近 30d refund 事件等）
   - 预测新的 multiplier
   - 计算 `ml_v2` 调整因子
3. 若没有 active model 或推理异常：
   - 自动回退到 RULE_V1

也就是说，现在的 Offer 已经不是单纯规则价，而是：

```text
RULE_V1 baseline + ML_V2 adjustment
```

### 当前在线特征（V2）
- route / origin / destination / cabin / aircraft / airline
- distance_km
- days_to_departure
- departure weekday / month / hour
- is_weekend / is_peak_hour
- party size / baggage pieces / seat selection flag
- search_heat
- held_count / confirmed_count / available_estimate
- held_ratio / confirmed_ratio / live_load_factor
- recent_paid_orders_6h / recent_paid_orders_24h
- route_ticketed_orders_7d / route_refund_events_30d
- route-level pricing params
- RULE_V1 baseline multiplier

### 当前训练数据来源（V2）
- **synthetic rows**：基于当前航班实例、舱位容量、搜索热度、库存压力、近期订单节奏等生成
- **observed order rows**：如果当前系统中已经有订单，会把订单快照也并入训练集

### 当前模型
- `GradientBoostingRegressor`
- artifact 落在 `PRICING_MODEL_DIR`
- dataset CSV 也会一起保存，方便你后续 debug 特征

---

## 已实现接口清单（按领域）

### Member
- `POST /member/member/send-code`
- `POST /member/member/login`
- `GET /member/passenger/query-mine`
- `POST /member/passenger/save`
- `DELETE /member/passenger/delete/<id>`

### Supply
- `GET/POST /business/api/v1/airports/`
- `GET/POST /business/api/v1/routes/`
- `GET/POST /business/api/v1/aircraft/`
- `GET/POST /business/api/v1/seat-layouts/`
- `GET/POST /business/api/v1/flights/`
- `GET/POST /business/api/v1/flight-instances/`

### Shopping / Offers / Inventory
- `GET /business/api/v1/search/flights/`
- `POST /business/api/v1/offers/quote/`
- `GET /business/api/v1/offers/<offer_id>/`
- `POST /business/api/v1/holds/`
- `GET /business/api/v1/holds/<hold_id>/`
- `POST /business/api/v1/holds/<hold_id>/release/`

### Orders / Payments
- `POST /business/api/v1/orders/`
- `GET /business/api/v1/orders/`
- `GET /business/api/v1/orders/<order_no>/`
- `POST /business/api/v1/payments/intents/`
- `POST /business/api/v1/payments/webhook/`

### Servicing
- `GET/POST /business/api/v1/fare-rule-profiles/`
- `GET/PUT/DELETE /business/api/v1/fare-rule-profiles/<id>/`
- `POST /business/api/v1/orders/<order_no>/refund-quote/`
- `POST /business/api/v1/orders/<order_no>/refund-submit/`
- `POST /business/api/v1/orders/<order_no>/change-quote/`
- `POST /business/api/v1/orders/<order_no>/change-submit/`
- `GET /business/api/v1/orders/<order_no>/services/`

### Journey
- `GET /business/api/v1/orders/<order_no>/journey/`
- `GET /business/api/v1/orders/<order_no>/seat-map/`
- `POST /business/api/v1/orders/<order_no>/seat-select/`
- `POST /business/api/v1/orders/<order_no>/seat-release/`
- `POST /business/api/v1/orders/<order_no>/baggage-quote/`
- `POST /business/api/v1/orders/<order_no>/baggage-purchase/`
- `POST /business/api/v1/orders/<order_no>/checkin-eligibility/`
- `POST /business/api/v1/orders/<order_no>/checkin-submit/`
- `GET /business/api/v1/orders/<order_no>/boarding-passes/`

### Pricing
- `GET /business/api/v1/pricing/models/`
- `GET /business/api/v1/pricing/models/active/`
- `POST /business/api/v1/pricing/models/train/`
- `POST /business/api/v1/pricing/models/<version>/activate/`
- `POST /business/api/v1/pricing/preview/`

---

## Milestone 9 这轮具体实现了什么

### 监控指标
- 新增 `backend/core/metrics.py`
- `/metrics` 直接输出 Prometheus exposition 格式
- HTTP 中间件会采集：请求总量、耗时 histogram、按 route/view/status 分维度统计
- 业务层会采集：
  - 搜索请求 / 返回结果数 / cache hit ratio
  - Offer 报价次数与金额
  - Hold create / release / confirm
  - Order create / payment intent / payment webhook / ticket issue
  - refund / change / journey / pricing preview / agent run

### 自定义状态指标
- 订单状态数：`airline_order_status_total`
- 支付状态数：`airline_payment_status_total`
- 机票状态数：`airline_ticket_status_total`
- 服务记录数：`airline_service_record_total`
- Journey 状态数：`airline_journey_state_total`
- Agent run / session 状态数
- 定价模型状态与 active model 信息
- 当前活跃 hold 数
- Celery 队列深度（Redis broker）

### 压测与可视化
- 新增 `scripts/loadtest/locustfile.py`
  - 用户画像 1：搜索 + 报价
  - 用户画像 2：搜索 + 报价 + hold + order + payment
  - 用户画像 3：上面链路 + Journey smoke（seat/baggage/check-in）
- 新增 `monitoring/prometheus/prometheus.yml`
- 新增 Grafana datasource / dashboard provisioning
- 新增 Dashboard：`Airline Ticketing - Milestone 9 Overview`

### 与现有里程碑的配合
- 这轮没有改接口契约，所有埋点都是顺着现有 service layer 加进去的
- Agent 跑出来的订单、Journey 操作、Pricing preview 也会进入同一套指标口径
- 压测脚本会先走登录 / 乘机人创建，再进入 Search -> Offer -> Hold -> Order -> Payment 链路

---

## 当前还没有做的部分

### 动态定价部分
- 还没有真正接外部市场数据源
- 还没有独立的特征仓 / 特征服务
- 还没有模型自动重训调度
- 还没有 A/B test / shadow inference
- 还没有在线 explainability（例如 SHAP）
- 现在仍然是 **单模型、单目标（multiplier）** 的 V2 MVP

### 其他领域
- 还没有 seat-level pre-hold
- 还没有真实支付 / 退款 / ancillary settlement
- 还没有值机后的 boarded / gate close / no-show 更细状态
- 还没有告警规则、SLO/SLI、长期 retention / remote_write
- 还没有多 worker / 多实例下的系统级对比基准

---

## Quick start（推荐）

### 1. 复制环境变量

```bash
cp .env.example .env
```

### 2. 启动服务

```bash
docker compose up --build
```

这会同时启动：
- Django backend
- Celery worker / beat
- Postgres / Redis
- Prometheus / Grafana / Locust

### 3. 数据库迁移

```bash
docker compose exec backend python manage.py migrate
```

### 4. 生成 demo 数据（仅基础数据）

```bash
docker compose exec backend python manage.py seed_demo_data --days 15
```

### 5. 生成 demo 数据 + 自动训练定价模型（推荐）

```bash
docker compose exec backend python manage.py seed_demo_data --days 15 --train-pricing-model
```

### 6. 单独训练 / 重训定价模型

```bash
docker compose exec backend python manage.py train_pricing_model   --days-ahead 45   --samples-per-instance 24   --activate   --include-order-history   --ensure-future-instances
```

### 7. 查看监控与压测

- Django metrics：`http://localhost:8000/metrics`
- Prometheus：`http://localhost:9090`
- Grafana：`http://localhost:3000`（默认 `admin/admin`）
- Locust：`http://localhost:8089`

---

## 本地开发（SQLite）

```bash
cd backend
DB_ENGINE=sqlite python manage.py migrate
DB_ENGINE=sqlite python manage.py seed_demo_data --days 15 --train-pricing-model
DB_ENGINE=sqlite python manage.py runserver 0.0.0.0:8000
```

前端：

```bash
cd frontend
npm install
npm run dev
```

---

## 常用 Makefile 命令

```bash
make up
make migrate
make seed-demo
make seed-demo-with-pricing
make pricing-train
make test
make frontend-build
make monitoring-up
make metrics-curl
make loadtest-ui
make loadtest-headless-smoke
```

---

## 当前验证情况

本轮代码已实际验证：
- `python manage.py test` 通过
- `python manage.py migrate` 通过
- `python manage.py seed_demo_data --days 7 --train-pricing-model` 通过
- `curl http://localhost:8000/metrics` 可返回 Prometheus 指标文本
- `locustfile.py` 已完成语法检查
- Offer 报价在有 active model 时已返回 `ML_V2`
- 无 active model 时仍会回退 `RULE_V1`
