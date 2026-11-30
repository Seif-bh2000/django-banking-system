from django.test import TestCase
from django.core import mail
from django.test import override_settings
from django.urls import reverse

from user_auths.models import CustomUser


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class RegistrationEmailVerificationTests(TestCase):
    def setUp(self):
        self.registration_url = reverse("user_auths:sign-up")
        self.registration_data = {
            "username": "new-customer",
            "email": "customer@example.com",
            "password1": "Strong-password-923!",
            "password2": "Strong-password-923!",
        }

    def test_registration_creates_inactive_user_and_sends_verification_email(self):
        response = self.client.post(self.registration_url, self.registration_data)

        user = CustomUser.objects.get(email="customer@example.com")
        self.assertFalse(user.is_active)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("/user/verify-email/", mail.outbox[0].body)
        self.assertRedirects(response, reverse("user_auths:sign-in"))

    def test_verification_activates_user(self):
        self.client.post(self.registration_url, self.registration_data)
        user = CustomUser.objects.get(email="customer@example.com")
        verification_path = mail.outbox[0].body.splitlines()[3]
        verification_url = verification_path.split("http://testserver", 1)[1]

        response = self.client.get(verification_url)

        user.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn(user.account.pin_number, mail.outbox[1].body)
        self.assertEqual(mail.outbox[1].to, [user.email])
        self.assertRedirects(response, reverse("user_auths:sign-in"))

    def test_duplicate_email_is_rejected(self):
        CustomUser.objects.create_user(
            username="existing-customer",
            email="customer@example.com",
            password="Strong-password-923!",
        )

        response = self.client.post(self.registration_url, self.registration_data)

        self.assertEqual(CustomUser.objects.filter(email="customer@example.com").count(), 1)
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(response.status_code, 200)

    def test_pending_user_can_resend_verification_with_original_credentials(self):
        self.client.post(self.registration_url, self.registration_data)

        response = self.client.post(self.registration_url, self.registration_data)

        self.assertEqual(len(mail.outbox), 2)
        self.assertRedirects(response, reverse("user_auths:sign-in"))

    def test_pending_user_cannot_resend_with_wrong_password(self):
        self.client.post(self.registration_url, self.registration_data)
        retry_data = self.registration_data.copy()
        retry_data["password1"] = "Wrong-password-923!"
        retry_data["password2"] = "Wrong-password-923!"

        response = self.client.post(self.registration_url, retry_data)

        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(response.status_code, 200)
