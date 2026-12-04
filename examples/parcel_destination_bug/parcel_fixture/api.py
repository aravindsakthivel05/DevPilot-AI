from .models import Parcel


def shipping_quote(weight_kg, destination):
    """Return a USD quote for a domestic or international destination."""
    parcel = Parcel(weight_kg, destination)
    parcel.validate()
    rate = 12.0 if parcel.destination == "international" else 5.0
    return {"currency": "USD", "amount": round(max(10.0, parcel.weight_kg * rate), 2)}
