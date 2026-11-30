import unicodedata
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from account .models import KYC, Account
from core.models import Transaction


def _normalize_pin(value):
    try:
        normalized = "".join(
            str(unicodedata.decimal(character)) for character in value.strip()
        )
    except ValueError:
        return ""
    return normalized if len(normalized) == 4 else ""


def _get_pending_transfer(user, account_number, transaction_id):
    return get_object_or_404(
        Transaction.objects.select_related("sender_account", "recipient_account"),
        transaction_id=transaction_id,
        sender=user,
        sender_account__user=user,
        recipient_account__account_number=account_number,
        transaction_type="transfer",
        status="processing",
    )


@login_required
def search_users_by_account_number(request):
    
    kyc = KYC.objects.get(user=request.user)
    account = Account.objects.get(user=request.user)
    account_query = Account.objects.all()
    query = request.POST.get("account_number")
    
    if query:
        account_query = account_query.filter(
            Q(account_number=query)|
            Q(account_id=query) 
        ).distinct()
    
    context = {
        "kyc": kyc,
        "account": account,
        "account_query": account_query,
        "query": query,
    }
    return render(request, "transfer/search-user-by-account-number.html", context)

def amount_transfer(request, account_number):
    kyc = KYC.objects.get(user=request.user)
    account = Account.objects.get(user=request.user)
    
    try:
        account_query = Account.objects.get(account_number=account_number)
    except: 
        messages.warning(request, "Account does not exist.")
        return redirect("core:search-account")
    
    context = { 
        "kyc": kyc,
        "account": account,
        "account_query": account_query,
    }
    return render(request, "transfer/amount-transfer.html", context)
    
def amount_transfer_process(request, account_number): 
    account = Account.objects.get(account_number=account_number) 
    sender = request.user
    recipient = account.user
    
    sender_account = request.user.account 
    recipient_account = account 
    
    if request.method == "POST":
        amount = request.POST.get("amount-send")
        description = request.POST.get("description")
        
        if sender_account.account_balance >= Decimal(amount):
            new_transaction = Transaction.objects.create(
                user=request.user,
                amount=amount,
                payment_description=description,
                sender=sender,
                recipient=recipient,
                sender_account=sender_account,
                recipient_account=recipient_account,
                status="processing",
                transaction_type="transfer",
            )
            new_transaction.save()
            
            # Get ID of newly created transaction
            transaction_id = new_transaction.transaction_id
            return redirect("core:transfer-confirmation", account.account_number, transaction_id)
        else: 
            messages.warning(request, "Insufficient Funds.")
            return redirect("core:amount-transfer", account.account_number)
    else:
            messages.warning(request, "Error occurred. Try again later.")
            return redirect("account:account")
             
def transfer_confirmation(request, account_number, transaction_id):
    kyc = KYC.objects.get(user=request.user)
    account = Account.objects.get(user=request.user)
    
    try: 
        account_query = Account.objects.get(account_number=account_number)
        transaction = Transaction.objects.get(transaction_id=transaction_id)
    except:
        messages.warning(request, "Transaction does not exist.")
        return redirect("account:account")
    
    context = {
        "kyc": kyc,
        "account": account,
        "account_query": account_query,
        "transaction": transaction,
    }
    return render(request, "transfer/transfer-confirmation.html", context)

@login_required
def transfer_process(request, account_number, transaction_id):
    if request.method == "POST":
        transaction = _get_pending_transfer(
            request.user, account_number, transaction_id
        )
        sender_account = transaction.sender_account
        recipient_account = transaction.recipient_account
        pin_number = _normalize_pin(request.POST.get("pin-number", ""))
        
        if pin_number and pin_number == sender_account.pin_number:
            transaction.status = "completed"
            transaction.save()

            sender_account.account_balance -= transaction.amount
            sender_account.save()
            
            recipient_account.account_balance += transaction.amount
            recipient_account.save()
            
            messages.success(request, "Transfer Successful.")
            return redirect(
                "core:transfer-completed",
                recipient_account.account_number,
                transaction.transaction_id,
            )
        else:
            messages.warning(
                request,
                f"Incorrect PIN. Use the 4-digit PIN sent to {request.user.email} "
                "for this sender account.",
            )
            return redirect(
                "core:transfer-confirmation",
                recipient_account.account_number,
                transaction.transaction_id,
            )
    else: 
        messages.warning(request, "An error occurred, try again later.")
        return redirect("account:account")


def transfer_completed(request, account_number, transaction_id):
    kyc = KYC.objects.get(user=request.user)
    account = Account.objects.get(user=request.user)
    
    try: 
        account_query = Account.objects.get(account_number=account_number)
        transaction = Transaction.objects.get(transaction_id=transaction_id)
    except:
        messages.warning(request, "Transfer does not exist.")
        return redirect("account:account")
    
    context = {
        "kyc": kyc,
        "account": account,
        "account_query": account_query,
        "transaction": transaction,
    }
    return render(request, "transfer/transfer-completed.html", context)