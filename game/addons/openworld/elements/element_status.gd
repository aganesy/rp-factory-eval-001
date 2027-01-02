class_name ElementStatus
extends RefCounted
## Elements on one fighter and what reactions have left behind. Part of a [CombatComponent].

const EPSILON: float = 0.00001

## Seconds for which the fighter still cannot move or act.
var hold: float = 0.0

## Each entry has name, strength and decay. The oldest comes first.
var _elements: Array[Dictionary] = []
## Each entry has cause, source, amount, interval, wait and left.
var _pulses: Array[Dictionary] = []


## Names of the elements on the fighter, the oldest first.
func names() -> Array[StringName]:
	var found: Array[StringName] = []
	for entry: Dictionary in _elements:
		found.append(entry["name"])
	return found


func strength(element: StringName) -> float:
	for entry: Dictionary in _elements:
		if entry["name"] == element:
			return entry["strength"]
	return 0.0


func is_held() -> bool:
	return hold > EPSILON


## An element arrives. It reacts with those on the fighter, the oldest first, until its strength is used up.
## Without a reaction it stays. Then a repeated element renews its strength, but never adds to it.
func apply(element: ElementData, amount: float, table: ReactionTable) -> Array[ReactionData]:
	var caused: Array[ReactionData] = []
	var left: float = amount
	for entry: Dictionary in _elements.duplicate():
		var reaction: ReactionData = table.find(entry["name"], element.name) if table and left > EPSILON else null
		if reaction == null:
			continue
		var used: float = minf(left, entry["strength"] / reaction.consumption)
		left -= used
		entry["strength"] -= used * reaction.consumption
		if entry["strength"] <= EPSILON:
			_elements.erase(entry)
		caused.append(reaction)
	if caused.is_empty() and amount > EPSILON:
		_keep(element, amount)
	return caused


## Starts damage over time. The same cause starts again instead of adding up, and keeps the higher damage.
func add_pulses(reaction: ReactionData, source: StringName, amount: float) -> void:
	var highest: float = amount
	for entry: Dictionary in _pulses.duplicate():
		if entry["cause"] == reaction.name:
			highest = maxf(highest, entry["amount"])
			_pulses.erase(entry)
	_pulses.append({"cause": reaction.name, "source": source, "amount": highest,
			"interval": reaction.pulse_interval, "wait": reaction.pulse_interval, "left": reaction.pulses})


## Lets time pass. Returns the pulses that are due, each with amount, source and cause.
func step(delta: float) -> Array[Dictionary]:
	hold = maxf(hold - delta, 0.0)
	for entry: Dictionary in _elements.duplicate():
		entry["strength"] -= entry["decay"] * delta
		if entry["strength"] <= EPSILON:
			_elements.erase(entry)
	var due: Array[Dictionary] = []
	for entry: Dictionary in _pulses.duplicate():
		entry["wait"] -= delta
		while entry["wait"] <= EPSILON and entry["left"] > 0:
			entry["wait"] += entry["interval"]
			entry["left"] -= 1
			due.append(entry)
		if entry["left"] <= 0:
			_pulses.erase(entry)
	return due


func clear() -> void:
	hold = 0.0
	_elements.clear()
	_pulses.clear()


func export_state() -> Dictionary:
	var elements: Array[Dictionary] = []
	for entry: Dictionary in _elements:
		elements.append(entry.merged({"name": String(entry["name"])}, true))
	var pulses: Array[Dictionary] = []
	for entry: Dictionary in _pulses:
		pulses.append(entry.merged({"cause": String(entry["cause"]), "source": String(entry["source"])}, true))
	return {"hold": hold, "elements": elements, "pulses": pulses}


func restore_state(state: Dictionary) -> void:
	clear()
	hold = state["hold"]
	for entry: Dictionary in state["elements"]:
		_elements.append(entry.merged({"name": StringName(entry["name"])}, true))
	for entry: Dictionary in state["pulses"]:
		_pulses.append(entry.merged({"cause": StringName(entry["cause"]), "source": StringName(entry["source"]),
				"left": int(entry["left"])}, true))


func _keep(element: ElementData, amount: float) -> void:
	for entry: Dictionary in _elements:
		if entry["name"] == element.name:
			entry["strength"] = maxf(entry["strength"], amount)
			return
	_elements.append({"name": element.name, "strength": amount, "decay": element.decay})
