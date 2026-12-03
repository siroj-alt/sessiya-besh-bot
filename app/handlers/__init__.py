"""Barcha routerlar. TARTIB MUHIM: menyu birinchi (tugma har qanday holatdan chiqaradi), zaxira oxirida."""
from . import admin, extras, fallback, menu, orders, results

routers = [
    menu.router,
    admin.router,
    orders.router,
    extras.router,
    results.router,
    fallback.router,
]
