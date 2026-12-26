from .roles import COMMUNITY_VOLUNTEER_ROLE, EVENTS_MANAGER_ROLE, user_has_any_portal_role


def portal_roles(request):
    return {
        'is_events_manager': user_has_any_portal_role(request.user, EVENTS_MANAGER_ROLE),
        'is_community_volunteer': user_has_any_portal_role(request.user, COMMUNITY_VOLUNTEER_ROLE),
    }
