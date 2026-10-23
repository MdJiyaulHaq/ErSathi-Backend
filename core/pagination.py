"""Shared pagination for the API.

DRF's stock PageNumberPagination ignores ?page_size= unless
page_size_query_param is set — list endpoints were silently stuck at
PAGE_SIZE=10 no matter what clients requested. This class is the
single place the behavior is defined.
"""

from rest_framework.pagination import PageNumberPagination


class StandardPagination(PageNumberPagination):
    """Page-number pagination that honors ?page_size= up to a cap."""

    page_size = 10
    page_size_query_param = "page_size"
    # Generous cap for power users; still bounds response size.
    max_page_size = 100
