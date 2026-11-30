import logging
import smtplib

from django.conf import settings
from django.core import signing
from django.core.mail import send_mail
from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from django.urls import reverse

from account.models import Account
from user_auths.models import CustomUser
from user_auths.forms import CustomUserRegistrationForm


EMAIL_VERIFICATION_SALT = "user_auths.verify_email"
EMAIL_VERIFICATION_MAX_AGE = 60 * 60 * 24

logger = logging.getLogger(__name__)


def _send_verification_email(request, user):
    token = signing.dumps(
        {"user_id": user.pk, "email": user.email},
        salt=EMAIL_VERIFICATION_SALT,
    )
    verification_url = request.build_absolute_uri(
        reverse("user_auths:verify-email", kwargs={"token": token})
    )
    send_mail(
        subject="Verify your KCoin email address",
        message=(
            f"Hello {user.username},\n\n"
            "Confirm your email address to activate your KCoin account:\n"
            f"{verification_url}\n\n"
            "This link expires in 24 hours."
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )


def RegisterView(request):
    if request.user.is_authenticated:
        messages.warning(request, "You are already logged in.")
        return redirect("account:account")

    if request.method == "POST":
        form = CustomUserRegistrationForm(request.POST)
        if form.is_valid():
            new_user = form.save(commit=False)
            new_user.is_active = False
            new_user.save()

            try:
                _send_verification_email(request, new_user)
            except (OSError, smtplib.SMTPException):
                logger.exception(
                    "Could not send email verification for user id %s",
                    new_user.pk,
                )
                messages.error(
                    request,
                    "Your account is pending verification, but the email could not "
                    "be sent. Correct the email settings and submit the same "
                    "registration details again to resend the link.",
                )
                return redirect("user_auths:sign-up")
            messages.success(
                request,
                "Your account was created. Check your email to activate it.",
            )
            return redirect("user_auths:sign-in")

        if set(form.errors) == {"email"}:
            pending_user = CustomUser.objects.filter(
                email=form.cleaned_data.get("email"),
                is_active=False,
            ).first()
            password = form.cleaned_data.get("password1")
            if (
                pending_user
                and pending_user.username == form.cleaned_data.get("username")
                and password
                and password == form.cleaned_data.get("password2")
                and pending_user.check_password(password)
            ):
                try:
                    _send_verification_email(request, pending_user)
                except (OSError, smtplib.SMTPException):
                    logger.exception(
                        "Could not resend email verification for user id %s",
                        pending_user.pk,
                    )
                    messages.error(
                        request,
                        "The verification email could not be sent. Check the email "
                        "settings and try again.",
                    )
                    return redirect("user_auths:sign-up")
                messages.success(
                    request,
                    "We sent a new verification link. Check your email.",
                )
                return redirect("user_auths:sign-in")
    else:
        form = CustomUserRegistrationForm()

    context = {
        "signup_form": form
    }
    return render(request, "user_auths/sign-up.html", context)


def VerifyEmailView(request, token):
    try:
        payload = signing.loads(
            token,
            salt=EMAIL_VERIFICATION_SALT,
            max_age=EMAIL_VERIFICATION_MAX_AGE,
        )
    except signing.SignatureExpired:
        messages.error(request, "This verification link has expired.")
        return redirect("user_auths:sign-in")
    except signing.BadSignature:
        messages.error(request, "This verification link is invalid.")
        return redirect("user_auths:sign-in")

    try:
        user = CustomUser.objects.get(
            pk=payload["user_id"],
            email=payload["email"],
        )
    except (CustomUser.DoesNotExist, KeyError, TypeError):
        messages.error(request, "This verification link is invalid.")
        return redirect("user_auths:sign-in")

    if user.is_active:
        messages.info(request, "This email address has already been verified.")
    else:
        try:
            account = user.account
        except Account.DoesNotExist:
            logger.exception(
                "Account is missing for user id %s during email verification",
                user.pk,
            )
            messages.error(
                request,
                "The account could not be activated. Please contact support.",
            )
            return redirect("user_auths:sign-in")

        try:
            send_mail(
                subject="Your KCoin transfer PIN",
                message=(
                    f"Hello {user.username},\n\n"
                    f"Your KCoin transfer PIN is: {account.pin_number}\n\n"
                    "Keep this PIN secret. KCoin support will never ask you to "
                    "share it."
                ),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[user.email],
                fail_silently=False,
            )
        except (OSError, smtplib.SMTPException):
            logger.exception(
                "Could not send transfer PIN for user id %s",
                user.pk,
            )
            messages.error(
                request,
                "Your PIN email could not be sent. The account remains inactive. "
                "Please try the verification link again after correcting the "
                "email settings.",
            )
            return redirect("user_auths:sign-in")

        user.is_active = True
        user.save(update_fields=["is_active"])
        messages.success(
            request,
            "Your email address is verified. We sent your transfer PIN; you can "
            "now sign in.",
        )
    return redirect("user_auths:sign-in")


def LoginView(request):
    if request.method == "POST":
        email = request.POST.get("email")
        password = request.POST.get("password")
        
        try:
            user = CustomUser.objects.get(email=email)
            user = authenticate(request, email=email, password=password)
            
            if user is not None:
                login(request, user)
                messages.success(request, "You have successfully logged in.")
                return redirect("account:account")
            else: 
                messages.warning(request, "Username or password is incorrect.")
                return redirect("user_auths:sign-in")
        except: 
            messages.warning(request, "User does not exist.")
    
    if request.user.is_authenticated:
        messages.warning(request, "You are already logged in.")
        return redirect("account:account")
        
    return render(request, "user_auths/sign-in.html")

def LogoutView(request):
    logout(request)
    messages.success(request, "You have been logged out.")
    return redirect("user_auths:sign-in")
