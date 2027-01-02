class_name DamageFormula
extends Resource
## Turns a hit into damage. Extend it and override [method compute] to give a game its own rules.
##
## By default damage = attack value * attack damage * 100 / (100 + defense). Defense therefore always
## helps, and no amount of it makes a target immune.

@export_range(1.0, 100000.0) var defense_scale: float = 100.0


func compute(attacker: CombatStats, target: CombatStats, attack: AttackData) -> float:
	return attacker.attack * attack.damage * defense_scale / (defense_scale + target.defense)
