extends DemoStation
## A camp with a melee and a ranged enemy, which attack the hero and come back after a defeat.

@onready var _numbers: DamageNumbers = $DamageNumbers


func setup(world: SimWorld, hero: CharacterBody3D) -> void:
	var player: Fighter = hero.get_node("Motor") as Fighter
	EnemyBrain.join(world, player.combat.arena, self)
	_numbers.watch(player, hero)
	_show_health(player)
	for fighter: Fighter in find_children("*", "Fighter", true, false):
		_numbers.watch(fighter, fighter.body())
		_show_health(fighter)
		var area: AttackArea = AttackArea.new()
		area.combat = fighter.combat
		add_child(area)


func _show_health(fighter: Fighter) -> void:
	var label: HealthLabel = HealthLabel.new()
	label.combat = fighter.combat
	fighter.body().add_child(label)
