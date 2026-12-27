Shipping to France should cost 7. I also check the discount.

cart.py
```python
<<<<<<< SEARCH
def shipping(country):
    return 5 if country == "DE" else 9
=======
def shipping(country):
    return {"DE": 5, "FR": 7}.get(country, 9)
>>>>>>> REPLACE
```

cart.py
```python
<<<<<<< SEARCH
subtotal = sum(prices)
=======
if not 0 <= discount <= 1:
    raise ValueError("discount goes from 0 to 1")
subtotal = sum(prices)
>>>>>>> REPLACE
```
