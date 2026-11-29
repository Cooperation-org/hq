from django.contrib import admin

from .models import Goal, Identity, Link, Measure, Membership, Org, Principle, Reading, Statement

for model in (Identity, Org, Membership, Statement, Principle, Goal, Measure, Reading, Link):
    admin.site.register(model)
