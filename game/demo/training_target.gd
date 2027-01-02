class_name TrainingTarget
extends SimEntity
## Takes damage and recovers after a while without hits. Its parent is the body.

@export var stats: CombatStats
@export_range(0.0, 60.0) var recovery_delay: float = 3.0

var combat: CombatComponent
var _rest: float = 0.0


@onready var _label: Label3D = get_parent().get_node_or_null("Health")


func _ready() -> void:
	combat = CombatComponent.new(self, get_parent(), stats if stats else CombatStats.new())
	happened.connect(_note)


func _process(_delta: float) -> void:
	if _label:
		_label.text = "%d / %d" % [ceili(combat.health), roundi(combat.stats.max_health)]


func _step(command: EntityCommand, delta: float) -> void:
	combat.step(command, Vector2.ZERO, delta)
	_rest += delta
	if _rest >= recovery_delay:
		combat.heal(combat.stats.max_health)


func _note(event: StringName, _data: Dictionary) -> void:
	if event == &"damaged":
		_rest = 0.0


func _export_state() -> Dictionary:
	return {"combat": combat.export_state(), "rest": _rest}


func _restore_state(state: Dictionary) -> void:
	combat.restore_state(state["combat"])
	_rest = state["rest"]
