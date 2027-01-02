class_name StaminaBar
extends ProgressBar
## Shows a [Stamina]. Only observes it, and hides while it is full.

@export var tired_color: Color = Color(0.9, 0.35, 0.25)
@export var stamina: Stamina:
	set(value):
		if stamina and stamina.changed.is_connected(_show):
			stamina.changed.disconnect(_show)
		stamina = value
		if stamina:
			stamina.changed.connect(_show)
			_show(stamina.value, stamina.maximum)
		else:
			hide()


func _init() -> void:
	show_percentage = false
	custom_minimum_size = Vector2(240.0, 12.0)
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	hide()


func _show(amount: float, maximum: float) -> void:
	max_value = maximum
	step = 0.0
	value = amount
	visible = amount < maximum
	self_modulate = tired_color if stamina.is_exhausted else Color.WHITE
