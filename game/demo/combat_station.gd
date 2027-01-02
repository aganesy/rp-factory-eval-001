extends DemoStation
## Targets to try attacks, the skill and the dodge on.

@onready var _numbers: DamageNumbers = $DamageNumbers


func setup(world: SimWorld, hero: CharacterBody3D) -> void:
	var fighter: Fighter = hero.get_node("Motor") as Fighter
	var area: AttackArea = AttackArea.new()
	area.combat = fighter.combat
	add_child(area)
	for body: Node3D in $Targets.get_children():
		var target: TrainingTarget = body.get_node("Entity") as TrainingTarget
		target.id = StringName("target_" + String(body.name).to_lower())
		world.register(target)
		fighter.combat.arena.add(target.combat)
		_numbers.watch(target, body)
