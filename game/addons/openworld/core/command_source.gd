class_name CommandSource
extends RefCounted
## Decides what one entity does. Subclasses read a player, an AI or a script, and never change game state.


## Returns the command of [param entity] for [param tick]. The default is to do nothing.
func sample(_entity: SimEntity, _tick: int) -> EntityCommand:
	return EntityCommand.new()
