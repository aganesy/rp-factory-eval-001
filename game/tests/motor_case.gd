class_name MotorTestCase
extends GameTestCase
## A test of characters that move in a world of blocks.

var world: SimWorld
var motor: CharacterMotor
## The events of every character from [method spawn].
var events: Array[StringName] = []


func spawn(id: StringName, where: Vector3 = Vector3.ZERO, made: CharacterMotor = CharacterMotor.new()) -> CharacterMotor:
	var body: CharacterBody3D = CharacterBody3D.new()
	var holder: CollisionShape3D = CollisionShape3D.new()
	var shape: CylinderShape3D = CylinderShape3D.new()
	shape.height = 1.8
	shape.radius = 0.35
	holder.shape = shape
	holder.position.y = 0.9
	body.add_child(holder)
	made.id = id
	made.settings = MovementSettings.new()
	body.add_child(made)
	body.position = where
	add(body)
	made.happened.connect(func(event: StringName, _data: Dictionary) -> void: events.append(event))
	check(world.register(made))
	return made


## Gives the same command to every character for some ticks.
func play(count_of_ticks: int, move: Vector2 = Vector2.ZERO, actions: int = 0, yaw: float = 0.0) -> void:
	var commands: Array[EntityCommand] = []
	for i: int in count_of_ticks:
		commands.append(EntityCommand.create(move, actions, Vector2(yaw, 0)))
	for id: StringName in world.ids():
		world.set_source(id, ScriptedCommandSource.new(commands, world.tick))
	var until: int = world.tick + count_of_ticks
	while world.tick < until:
		await world.ticked


func speed() -> float:
	return Vector2(motor.velocity.x, motor.velocity.z).length()


func count(event: StringName) -> int:
	return events.count(event)


func block(where: Vector3, size: Vector3, turned: float = 0.0) -> DemoBlock:
	var made: DemoBlock = DemoBlock.new()
	made.size = size
	made.position = where
	made.rotation_degrees.x = turned
	add(made)
	return made


## Rises away from the character, beginning two meters in front of it.
func slope(degrees: float) -> void:
	var up: Vector3 = Vector3.UP.rotated(Vector3.RIGHT, deg_to_rad(degrees))
	var along: Vector3 = Vector3.FORWARD.rotated(Vector3.RIGHT, deg_to_rad(degrees))
	block(Vector3(0, 0, -2) + along * 10.0 - up * 0.5, Vector3(6, 1, 20), degrees)
