from __future__ import annotations

from rest_framework.permissions import SAFE_METHODS, BasePermission

from apps.ops.models import OpsRole


class IsOpsAuthenticated(BasePermission):
    message = "管理员登录已失效，请重新登录。"

    def has_permission(self, request, view) -> bool:
        user = getattr(request, "user", None)
        return bool(user and getattr(user, "is_authenticated", False))


class OpsReadWritePermission(BasePermission):
    message = "当前管理员角色无权执行写操作。"
    writable_roles = {OpsRole.SUPERADMIN, OpsRole.OPERATOR}

    def has_permission(self, request, view) -> bool:
        user = getattr(request, "user", None)
        if not user or not getattr(user, "is_authenticated", False):
            return False
        if request.method in SAFE_METHODS:
            return True
        return getattr(user, "role", None) in self.writable_roles


class OpsSuperadminWritePermission(BasePermission):
    message = "只有超级管理员可以执行该操作。"

    def has_permission(self, request, view) -> bool:
        user = getattr(request, "user", None)
        if not user or not getattr(user, "is_authenticated", False):
            return False
        if request.method in SAFE_METHODS:
            return True
        return getattr(user, "role", None) == OpsRole.SUPERADMIN
