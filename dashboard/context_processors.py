from .role_gate import ROLES, SESSION_ROLE_KEY, SESSION_STAFF_NAME_KEY, get_current_role


def staff_role_context(request):
    role_key = get_current_role(request)
    role_cfg = ROLES.get(role_key) if role_key else None
    return {
        "current_role_key": role_key,
        "current_role_label": role_cfg["label"] if role_cfg else None,
        "current_staff_name": request.session.get(SESSION_STAFF_NAME_KEY, ""),
        "allowed_nav": role_cfg["allowed_nav"] if role_cfg else set(),
    }