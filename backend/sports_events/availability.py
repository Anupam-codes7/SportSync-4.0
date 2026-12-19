from .models import Event, Registration


def facility_events(facility, start, end):
    return Event.objects.filter(facility=facility, status=Event.Status.SCHEDULED,
                                starts_at__lt=end, ends_at__gt=start)


def customer_events(customer, start, end):
    return Registration.objects.filter(customer=customer, status=Registration.Status.CONFIRMED,
                                       event__status=Event.Status.SCHEDULED,
                                       event__starts_at__lt=end, event__ends_at__gt=start)
