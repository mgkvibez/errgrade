"""Four error bodies, three of which a client cannot use safely."""

from flask import jsonify


def charge_card(amount):
    """Stands in for the real gateway call the demo is about."""
    return {"amount": amount}


def charge(request):
    try:
        charge_card(request.json["amount"])
    except Exception as exc:
        return {"error": str(exc)}


def load(path):
    try:
        return open(path).read()
    except FileNotFoundError:
        return jsonify({"error": "failed", "traceback": "see logs"})


def export(name):
    return {"detail": "could not write /srv/app/exports/%s.csv" % name}


def refund(request):
    return {
        "error": {
            "code": "card_declined",
            "message": "the card was declined by the issuer; ask the customer for another card",
        }
    }
