extends Label
## Shows how many chests are open.

@export var goal: DemoGoal


func _process(_delta: float) -> void:
	text = "Chests: %d of %d" % [goal.opened.size(), goal.chests]
