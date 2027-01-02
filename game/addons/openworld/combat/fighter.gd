class_name Fighter
extends CharacterMotor
## A character that also fights. Players and enemies use it in place of [CharacterMotor].
##
## It starts attacks and dodges only on the ground, also if it just took hold of a wall there. They hold the character until they end, or until
## it changes to a better state, such as climbing.

## Height up to which a climbing character still counts as standing.
const FOOT: float = 0.1

@export var stats: CombatStats = CombatStats.new()
## Normal attacks in the order of the combo.
@export var combo: Array[AttackData] = []
@export var skill: AttackData
@export var dodge: DodgeData
## An attack without a held direction turns at once to the closest opponent within this many metres. 0 is off.
@export_range(0.0, 100.0, 0.1, "or_greater") var aim_distance: float = 0.0

var combat: CombatComponent


func _ready() -> void:
	combat = CombatComponent.new(self, body(), stats)
	combat.combo = combo
	combat.skill = skill
	combat.dodge = dodge
	combat.spend_stamina = func(cost: float) -> bool: return stamina == null or stamina.pay(cost)
	add_state(FightState.new())


func is_free() -> bool:
	return combat.moves_freely()


func _step(command: EntityCommand, delta: float) -> void:
	combat.can_start = grounded and state in [&"ground", &"fight"] or state == &"climb" and _stands_at_wall()
	var wanted: Vector3 = direction(command)
	combat.step(command, Vector2(wanted.x, wanted.z), delta)
	var actions: int = command.actions
	if combat.elements.is_held():
		# It may also be on a wall or in the air, where another state decides. Nothing new may start there.
		command = EntityCommand.create(Vector2.ZERO, command.actions & _held, command.look)
	super(command, delta)
	# A button that went down during the hold is no new press when the hold ends.
	_held = actions


## Who walks along a wall in a fight takes hold of it, often without noticing.
func _stands_at_wall() -> bool:
	return body().test_move(body().global_transform, Vector3.DOWN * FOOT)


func _export_state() -> Dictionary:
	var data: Dictionary = super()
	data["combat"] = combat.export_state()
	return data


func _restore_state(data: Dictionary) -> void:
	super(data)
	combat.restore_state(data["combat"])
