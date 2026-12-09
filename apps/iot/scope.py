from apps.facilities.models import Building


def buildings_for(user):
    if not user.is_authenticated or not user.is_active:
        return Building.objects.none()
    if user.is_superuser:
        return Building.objects.all()
    return Building.objects.filter(iot_memberships__user=user)
