from django.contrib import admin
from django.urls import path
from linkedtrust_auth.views import RedirectView

from api import auth, nav, views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("auth/login/", auth.login_page, name="login"),
    path("auth/logout/", auth.logout_view, name="logout"),
    path("auth/linkedtrust/redirect", RedirectView.as_view(), name="linkedtrust_start"),
    path("auth/linkedtrust/callback", auth.Callback.as_view(), name="linkedtrust_callback"),
    path("api/nav/", nav.nav),
    path("api/me/", views.MeView.as_view()),
    path("api/orgs/", views.OrgsView.as_view()),
    path("api/orgs/<slug:slug>/", views.HQView.as_view()),
    path("api/orgs/<slug:slug>/order/", views.OrderView.as_view()),
    path("api/orgs/<slug:slug>/<str:kind>/", views.RowsView.as_view()),
    path("api/orgs/<slug:slug>/<str:kind>/<int:pk>/", views.RowView.as_view()),
    path("thumbs/<str:name>", views.thumb),
    path("health/", views.health),
    path("", views.home),
    path("o/<slug:slug>/", views.page),
    path("s/<str:token>/", views.share),
]
