extends GameTestCase

const TICK: float = 1.0 / 60.0

var stamina: Stamina


func before_each() -> void:
	stamina = Stamina.new()
	stamina.maximum = 50.0
	stamina.recovery = 10.0
	stamina.recovery_delay = 0.5
	stamina.rested_at = 20.0
	add(stamina)


func advance(seconds: float) -> void:
	for i: int in roundi(seconds / TICK):
		stamina.advance(TICK)


func test_recovery_starts_after_the_delay_and_ends_at_the_maximum() -> void:
	check(stamina.drain(20.0))
	advance(0.5)
	near(stamina.value, 30.0)
	advance(1.0)
	near(stamina.value, 40.0, 0.2)
	advance(5.0)
	equal(stamina.value, 50.0)


func test_spending_again_restarts_the_delay() -> void:
	stamina.drain(10.0)
	advance(0.4)
	stamina.drain(10.0)
	advance(0.4)
	near(stamina.value, 30.0)


func test_exhaustion_blocks_until_enough_has_recovered() -> void:
	var events: PackedStringArray = []
	stamina.exhausted.connect(func() -> void: events.append("exhausted"))
	stamina.rested.connect(func() -> void: events.append("rested"))
	check(not stamina.drain(60.0), "the action has to stop")
	equal(stamina.value, 0.0)
	advance(0.5 + 1.9)
	check(not stamina.available())
	check(not stamina.drain(1.0))
	check(not stamina.pay(1.0))
	near(stamina.value, 19.0, 0.2, "a refused action spends nothing")
	advance(0.2)
	check(stamina.available())
	equal(events, PackedStringArray(["exhausted", "rested"]))


func test_single_payment_needs_the_full_amount() -> void:
	check(stamina.pay(30.0))
	check(not stamina.pay(30.0))
	equal(stamina.value, 20.0)
	check(stamina.pay(20.0))
	check(stamina.is_exhausted)


func test_free_action_does_not_stop_recovery() -> void:
	stamina.drain(10.0)
	advance(0.5)
	check(stamina.drain(0.0))
	advance(0.5)
	check(stamina.value > 44.0)


func test_rest_threshold_above_the_maximum_can_be_reached() -> void:
	stamina.rested_at = 999.0
	stamina.drain(50.0)
	advance(6.0)
	check(stamina.available())


func test_state_survives_as_plain_data() -> void:
	stamina.drain(60.0)
	advance(stamina.recovery_delay / 2.0)
	var state: Dictionary = JSON.parse_string(JSON.stringify(stamina.export_state()))
	var copy: Stamina = stamina.duplicate()
	add(copy)
	copy.restore_state(state)
	for i: int in 200:
		stamina.advance(TICK)
		copy.advance(TICK)
		near(copy.value, stamina.value, 0.0001, "tick %d" % i)
	equal(copy.is_exhausted, stamina.is_exhausted)


func test_loading_does_not_end_the_exhaustion() -> void:
	stamina.drain(stamina.maximum)
	advance(stamina.recovery_delay + 0.5)
	check(stamina.value > 0.0 and stamina.is_exhausted)
	var copy: Stamina = stamina.duplicate()
	add(copy)
	copy.restore_state(JSON.parse_string(JSON.stringify(stamina.export_state())))
	check(not copy.available())
