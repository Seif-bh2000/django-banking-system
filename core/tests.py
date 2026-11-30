from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.test import RequestFactory, SimpleTestCase

from core.transfer import _normalize_pin, transfer_process


class TransferPinTests(SimpleTestCase):
    def test_normalize_pin_accepts_surrounding_whitespace(self):
        self.assertEqual(_normalize_pin(" 0123 \n"), "0123")

    def test_normalize_pin_converts_unicode_decimal_digits(self):
        self.assertEqual(_normalize_pin("٠١٢٣"), "0123")

    def test_transfer_uses_transaction_sender_account_pin(self):
        sender_account = SimpleNamespace(
            user_id=1,
            pin_number="0123",
            account_balance=Decimal("10.00"),
            save=Mock(),
        )
        recipient_account = SimpleNamespace(
            user=SimpleNamespace(),
            account_number="2171234567",
            account_balance=Decimal("0.00"),
            save=Mock(),
        )
        transaction = SimpleNamespace(
            sender_id=1,
            sender_account=sender_account,
            recipient_account=recipient_account,
            amount=Decimal("2.00"),
            transaction_id="TRNtest",
            status="processing",
            save=Mock(),
        )
        request = RequestFactory().post("/", {"pin-number": " ٠١٢٣ "})
        request.user = SimpleNamespace(pk=1, is_authenticated=True, email="sender@example.com")

        with (
            patch("core.transfer.get_object_or_404", return_value=transaction) as get_transaction,
            patch("core.transfer.messages.success"),
            patch("core.transfer.redirect") as redirect,
        ):
            transfer_process(request, recipient_account.account_number, transaction.transaction_id)

        self.assertEqual(
            get_transaction.call_args.kwargs,
            {
                "transaction_id": transaction.transaction_id,
                "sender": request.user,
                "sender_account__user": request.user,
                "recipient_account__account_number": recipient_account.account_number,
                "transaction_type": "transfer",
                "status": "processing",
            },
        )
        self.assertEqual(transaction.status, "completed")
        self.assertEqual(sender_account.account_balance, Decimal("8.00"))
        self.assertEqual(recipient_account.account_balance, Decimal("2.00"))
        redirect.assert_called_once_with(
            "core:transfer-completed",
            recipient_account.account_number,
            transaction.transaction_id,
        )

    def test_incorrect_pin_does_not_change_account_balances(self):
        sender_account = SimpleNamespace(
            user_id=1,
            pin_number="0123",
            account_balance=Decimal("10.00"),
            save=Mock(),
        )
        recipient_account = SimpleNamespace(
            user=SimpleNamespace(),
            account_number="2171234567",
            account_balance=Decimal("0.00"),
            save=Mock(),
        )
        transaction = SimpleNamespace(
            sender_id=1,
            sender_account=sender_account,
            recipient_account=recipient_account,
            amount=Decimal("2.00"),
            transaction_id="TRNtest",
            status="processing",
            save=Mock(),
        )
        request = RequestFactory().post("/", {"pin-number": "9999"})
        request.user = SimpleNamespace(pk=1, is_authenticated=True, email="sender@example.com")

        with (
            patch("core.transfer.get_object_or_404", return_value=transaction),
            patch("core.transfer.messages.warning") as warning,
            patch("core.transfer.redirect") as redirect,
        ):
            transfer_process(request, recipient_account.account_number, transaction.transaction_id)

        self.assertEqual(transaction.status, "processing")
        self.assertEqual(sender_account.account_balance, Decimal("10.00"))
        self.assertEqual(recipient_account.account_balance, Decimal("0.00"))
        warning.assert_called_once_with(
            request,
            "Incorrect PIN. Use the 4-digit PIN sent to sender@example.com "
            "for this sender account.",
        )
        redirect.assert_called_once_with(
            "core:transfer-confirmation",
            recipient_account.account_number,
            transaction.transaction_id,
        )

