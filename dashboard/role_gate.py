from functools import wraps
from django.contrib import messages
from django.shortcuts import redirect
from django.urls import reverse

ROLES = {
    "manager": {
        "label": "Boshqaruvchi",
        "pin": "1111",
        "home_url": "dashboard:home",
        "allowed_nav": {"dashboard", "menu", "hall", "waiter", "kitchen", "billing"},
    },
    "hall": {
        "label": "Zal va Bron menejeri",
        "pin": "2222",
        "home_url": "hall:overview",
        "allowed_nav": {"hall", "menu"},
    },
    "waiter": {
        "label": "Ofitsiant",
        "pin": "3333",
        "home_url": "orders:waiter",
        "allowed_nav": {"waiter", "menu"},
    },
    "kitchen": {
        "label": "Oshpaz (KDS)",
        "pin": "4444",
        "home_url": "orders:kitchen",
        "allowed_nav": {"kitchen", "menu"},
    },
    "cashier": {
        "label": "Kassir",
        "pin": "5555",
        "home_url": "billing:desk",
        "allowed_nav": {"billing"},
    },
}

SESSION_ROLE_KEY = "crm_active_role"
SESSION_STAFF_NAME_KEY = "crm_staff_name"


def get_current_role(request):
    role_key = request.session.get(SESSION_ROLE_KEY)
    if role_key in ROLES:
        return role_key
    return None


def set_role_session(request, role_key, staff_name=""):
    role_cfg = ROLES[role_key]
    request.session[SESSION_ROLE_KEY] = role_key
    request.session[SESSION_STAFF_NAME_KEY] = staff_name.strip() or role_cfg["label"]


def clear_role_session(request):
    request.session.pop(SESSION_ROLE_KEY, None)
    request.session.pop(SESSION_STAFF_NAME_KEY, None)


def role_required(nav_key):
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            role_key = get_current_role(request)
            login_path = reverse("dashboard:role_login")

            if not role_key:
                if request.path != login_path:
                    messages.info(request, "Davom etish uchun rolni tanlang va kirish kodini kiriting.")
                    return redirect("dashboard:role_login")
                return view_func(request, *args, **kwargs)

            role_cfg = ROLES[role_key]
            if nav_key not in role_cfg["allowed_nav"]:
                target_url_name = role_cfg["home_url"]
                target_path = reverse(target_url_name)
                if request.path != target_path:
                    messages.warning(
                        request,
                        f"Siz «{role_cfg['label']}» rolidasiz — bu bo‘lim sizning faoliyat darajangizga kirmaydi.",
                    )
                    return redirect(target_url_name)

            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorator