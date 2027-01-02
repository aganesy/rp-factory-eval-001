class_name ScriptedCommandSource
extends CommandSource
## Plays back a list of commands, one per tick, for tests, replays and cutscenes.

var commands: Array[EntityCommand] = []
var first_tick: int = 0


func _init(p_commands: Array[EntityCommand] = [], p_first_tick: int = 0) -> void:
	commands = p_commands
	first_tick = p_first_tick


func sample(_entity: SimEntity, tick: int) -> EntityCommand:
	var index: int = tick - first_tick
	return commands[index] if index >= 0 and index < commands.size() else EntityCommand.new()
