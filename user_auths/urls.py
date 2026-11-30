from django.urls import path
from user_auths import views

app_name = "user_auths"

urlpatterns = [
    path("sign-up/", views.RegisterView, name="sign-up"),
    path("verify-email/<str:token>/", views.VerifyEmailView, name="verify-email"),
    path("sign-in/", views.LoginView, name="sign-in"),
    path("sign-out/", views.LogoutView, name="sign-out"),
]
