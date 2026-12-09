from rest_framework.permissions import BasePermission


class IsInspector(BasePermission):
    """
    Grants access only to authenticated users in the 'Inspector' group.
    - Anonymous → 401
    - Authenticated non-inspector → 403
    - Inspector → allowed
    """

    message = "You must be an authenticated inspector to perform this action."

    def has_permission(self, request, view):
        return (
            request.user is not None
            and request.user.is_authenticated
            and request.user.groups.filter(name="Inspector").exists()
        )


class IsTeacher(BasePermission):
    """
    Grants access only to authenticated users in the 'Teacher' group.
    - Anonymous → 401
    - Authenticated non-teacher → 403
    - Teacher → allowed
    """

    message = "You must be an authenticated teacher to perform this action."

    def has_permission(self, request, view):
        return (
            request.user is not None
            and request.user.is_authenticated
            and request.user.groups.filter(name="Teacher").exists()
        )


class IsTeacherOrInspector(BasePermission):
    """
    Grants access to users in either the Teacher or Inspector group.
    Used for endpoints that both roles need to reach (e.g. lesson retrieval).
    """

    message = "You must be authenticated as a Teacher or Inspector."

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        return request.user.groups.filter(
            name__in=["Teacher", "Inspector"]
        ).exists()


class IsLessonOwner(BasePermission):
    """
    Object-level permission: only the teacher who owns the lesson may access it.
    Must be used together with IsTeacher.
    """

    message = "You do not have permission to access this lesson."

    def has_object_permission(self, request, view, obj):
        return obj.owner == request.user
