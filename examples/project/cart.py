def total(prices, discount=0):
    subtotal = sum(prices)
    return subtotal - subtotal * discount


def shipping(country):
    return 5 if country == "DE" else 9
