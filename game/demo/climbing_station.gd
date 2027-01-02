extends DemoStation
## Walls to climb. Shows the stamina of the hero.


func setup(_world: SimWorld, hero: CharacterBody3D) -> void:
	($Hud/Stamina as StaminaBar).stamina = (hero.get_node("Motor") as CharacterMotor).stamina
