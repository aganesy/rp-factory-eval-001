class_name ReactionTable
extends Resource
## All reactions of a game. Set it as [member CombatArena.reactions].

@export var reactions: Array[ReactionData] = []


## Returns the first reaction that fits, or null.
func find(on_target: StringName, arrives: StringName) -> ReactionData:
	for reaction: ReactionData in reactions:
		if reaction and reaction.fits(on_target, arrives):
			return reaction
	return null
