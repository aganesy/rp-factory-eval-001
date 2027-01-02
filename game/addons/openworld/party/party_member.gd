class_name PartyMember
extends Resource
## One character of a party. It never changes in the game, so a saved party can refer to it by its place.

@export var title: String = ""
@export var stats: CombatStats = CombatStats.new()
## Normal attacks in the order of the combo.
@export var combo: Array[AttackData] = []
@export var skill: AttackData
@export var dodge: DodgeData
## What the player sees, with the origin at the feet. [PartyFigure] shows it.
@export var figure: PackedScene
