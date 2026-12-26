from django import template

from hr.utils import dmy as format_dmy

register = template.Library()


@register.filter(name="dmy")
def dmy_filter(value):
    return format_dmy(value)


@register.filter(name="sub")
def sub_filter(a, b):
    try:
        return int(a) - int(b)
    except (TypeError, ValueError):
        return 0



@register.filter(name="get_item")
def get_item(mapping, key):
    if mapping is None:
        return None
    return mapping.get(key)