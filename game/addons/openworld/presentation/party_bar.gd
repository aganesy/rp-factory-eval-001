class_name PartyBar
extends VBoxContainer
## Lists the characters of a party with health and the cooldown of the skill. Only reads the party.

@export var party: PartyFighter
@export var health_colour: Color = Color(0.45, 0.9, 0.4)
@export var low_colour: Color = Color(1.0, 0.35, 0.2)
## Share of the health below which the bar has the other colour.
@export_range(0.0, 1.0, 0.05) var low: float = 0.3

var _labels: Array[Label] = []
var _bars: Array[ProgressBar] = []
var _fills: Array[StyleBoxFlat] = []


func _init() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE


func _process(_delta: float) -> void:
	if not is_instance_valid(party):
		return
	if _labels.size() != party.members.size():
		_build()
	for place: int in party.members.size():
		var member: PartyMember = party.members[place]
		var cooldown: float = party.skill_cooldown_of(place)
		var mark: String = "> " if place == party.active else ""
		_labels[place].text = "%s%d %s%s" % [mark, place + 1, member.title, "  %.1f s" % cooldown if cooldown > 0.0 else ""]
		_bars[place].max_value = member.stats.max_health
		_bars[place].value = party.health_of(place)
		_fills[place].bg_color = low_colour if party.health_of(place) < member.stats.max_health * low else health_colour
		var strength: float = 1.0 if place == party.active else 0.65
		_tint(place, Color(0.8, 0.35, 0.3, 0.6) if party.health_of(place) <= 0.0 else Color(1, 1, 1, strength))


func _tint(place: int, colour: Color) -> void:
	_labels[place].modulate = colour
	_bars[place].modulate = colour


func _build() -> void:
	for old: Node in get_children():
		old.free()
	_labels.clear()
	_bars.clear()
	_fills.clear()
	for member: PartyMember in party.members:
		var label: Label = Label.new()
		label.add_theme_font_size_override(&"font_size", 22)
		label.add_theme_constant_override(&"outline_size", 6)
		label.add_theme_color_override(&"font_outline_color", Color(0, 0, 0, 0.8))
		label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
		var bar: ProgressBar = ProgressBar.new()
		bar.show_percentage = false
		bar.step = 0.0
		bar.custom_minimum_size = Vector2(220, 12)
		var back: StyleBoxFlat = _style(Color(0, 0, 0, 0.7))
		back.set_border_width_all(2)
		back.border_color = Color(0, 0, 0, 0.7)
		var fill: StyleBoxFlat = _style(health_colour)
		bar.add_theme_stylebox_override(&"background", back)
		bar.add_theme_stylebox_override(&"fill", fill)
		bar.mouse_filter = Control.MOUSE_FILTER_IGNORE
		add_child(label)
		add_child(bar)
		_labels.append(label)
		_bars.append(bar)
		_fills.append(fill)


func _style(colour: Color) -> StyleBoxFlat:
	var style: StyleBoxFlat = StyleBoxFlat.new()
	style.bg_color = colour
	style.set_corner_radius_all(3)
	return style
