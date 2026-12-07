from rest_framework.permissions import BasePermission


class IsInspector(BasePermission):
    """
    Grants access only to authenticated users who belong to the 'Inspector' group.

    - Anonymous requests → 401 Unauthorized
    - Authenticated users not in 'Inspector' group → 403 Forbidden
    - Authenticated inspectors → allowed
    """

    message = "You must be an authenticated inspector to perform this action."

    def has_permission(self, request, view):
        return (
            request.user is not None
            and request.user.is_authenticated
            and request.user.groups.filter(name="Inspector").exists()
        )
