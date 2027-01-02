extends GameTestCase

var stamina: Stamina
var bar: StaminaBar


func before_each() -> void:
	stamina = Stamina.new()
	stamina.maximum = 50.0
	stamina.recovery_delay = 0.0
	add(stamina)
	bar = StaminaBar.new()
	add(bar)
	bar.stamina = stamina


func test_shows_spent_stamina_and_hides_when_full() -> void:
	check(not bar.visible)
	stamina.drain(12.5)
	check(bar.visible)
	equal([bar.value, bar.max_value], [37.5, 50.0])
	stamina.advance(10.0)
	check(not bar.visible)


func test_shows_stamina_that_enters_the_scene_later() -> void:
	var late: Stamina = Stamina.new()
	bar.stamina = late
	add(late)
	check(not bar.visible)
	equal(bar.value, late.maximum)


func test_exhaustion_has_its_own_color_until_rested() -> void:
	stamina.drain(50.0)
	equal(bar.self_modulate, bar.tired_color)
	stamina.advance(0.1)
	equal(bar.self_modulate, bar.tired_color)
	stamina.advance(1.5)
	equal(bar.self_modulate, Color.WHITE)


func test_follows_only_the_current_stamina() -> void:
	var other: Stamina = Stamina.new()
	add(other)
	bar.stamina = other
	stamina.drain(10.0)
	check(not bar.visible)
	bar.stamina = null
	other.drain(10.0)
	check(not bar.visible)
