from cart import shipping, total

assert total([10, 20]) == 30
assert total([10, 20], discount=0.5) == 15, "a 50% discount on 30 should give 15"
assert shipping("DE") == 5
print("all checks pass")
