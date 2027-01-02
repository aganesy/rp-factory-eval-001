extends DemoStation
## Pads that charge the attacks of the hero, and targets that show elements and reactions.

@export var reactions: ReactionTable

var _fighter: Fighter
var _hero: CharacterBody3D
var _signs: Dictionary[TrainingTarget, Label3D] = {}


func setup(world: SimWorld, hero: CharacterBody3D) -> void:
	_hero = hero
	_fighter = hero.get_node("Motor") as Fighter
	var arena: CombatArena = _fighter.combat.arena
	arena.reactions = reactions
	var numbers: DamageNumbers = DamageNumbers.new()
	add_child(numbers)
	for body: Node3D in $Targets.get_children():
		var target: TrainingTarget = body.get_node("Entity") as TrainingTarget
		target.id = StringName("element_target_" + String(body.name).to_lower())
		world.register(target)
		arena.add(target.combat)
		numbers.watch(target, body)
		_signs[target] = _add_sign(body)
		target.happened.connect(_on_happened.bind(target))
	world.ticked.connect(_on_ticked)


func _process(_delta: float) -> void:
	for target: TrainingTarget in _signs:
		var words: PackedStringArray = []
		for element: StringName in target.combat.elements.names():
			words.append(String(element).capitalize())
		if target.combat.elements.is_held():
			words.append("(held)")
		_signs[target].text = " + ".join(words)


func _on_ticked(_tick: int) -> void:
	for pad: ElementPad in $Pads.get_children():
		if pad.is_under(_hero):
			_charge(pad.element)


func _charge(element: ElementData) -> void:
	var combat: CombatComponent = _fighter.combat
	if combat.combo.is_empty() or combat.combo[0].element == element:
		return
	# The files are shared, so only copies may change.
	var charged: Array[AttackData] = []
	for attack: AttackData in combat.combo:
		charged.append(_with(attack, element))
	combat.combo = charged
	if combat.skill:
		combat.skill = _with(combat.skill, element)


static func _with(attack: AttackData, element: ElementData) -> AttackData:
	var copy: AttackData = attack.duplicate() as AttackData
	copy.element = element
	return copy


func _add_sign(body: Node3D) -> Label3D:
	var label: Label3D = Label3D.new()
	label.font_size = 56
	label.outline_size = 16
	label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	label.position.y = 2.9
	body.add_child(label)
	return label


## Shows the name of a reaction above the target for a moment.
func _on_happened(event: StringName, data: Dictionary, target: TrainingTarget) -> void:
	if event != &"reacted":
		return
	var label: Label3D = _add_sign(target.get_parent() as Node3D)
	label.text = String(data["reaction"]).capitalize() + "!"
	label.modulate = Color(1.0, 0.9, 0.4)
	var tween: Tween = label.create_tween()
	tween.tween_property(label, "position:y", 4.2, 1.0)
	tween.tween_callback(label.queue_free)
