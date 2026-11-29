from django.contrib import admin

from .models import Goal, Identity, Item, Link, Measure, Org, Principle, Reading, Statement

admin.site.register(Identity)
for model in (Org, Statement, Principle, Goal, Measure, Reading, Link):
    admin.site.register(model)


@admin.register(Item)
class ItemAdmin(admin.ModelAdmin):
    list_display = ("title", "created_by", "created_at")
