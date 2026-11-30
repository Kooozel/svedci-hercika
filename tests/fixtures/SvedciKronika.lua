
SvedciKronikaDB = {
	["client"] = 11507,
	["runs"] = {
		{
			["zone"] = "Wailing Caverns",
			["start"] = 1795540000,
			["stop"] = 1795545400,
			["me"] = "Kozel Mourningale",
			["addon"] = "0.1",
			["party"] = {
				["Kozel Mourningale"] = {
					["class"] = "DRUID",
					["level"] = 20,
				},
				["Johnie Rotking"] = {
					["class"] = "PALADIN",
					["level"] = 21,
				},
				["Zrza"] = {
					["class"] = "WARRIOR",
					["level"] = 21,
				},
			},
			["mobs"] = {
				["Deviate Raptor"] = 12,
				["Lady Anacondra"] = 1,
			},
			["events"] = {
				{
					["e"] = "pull",
					["t"] = 30,
					["by"] = "Zrza",
					["mob"] = "Deviate Raptor",
					["how"] = "aggro",
				}, -- [1]
				{
					["e"] = "ccbreak",
					["t"] = 32,
					["by"] = "Zrza",
					["aura"] = "Hibernate",
					["mob"] = "Deviate Raptor",
					["with"] = "Heroic Strike",
				}, -- [2]
				{
					["e"] = "death",
					["t"] = 40,
					["who"] = "Johnie Rotking",
					["by"] = "Deviate Raptor",
					["spell"] = "melee",
					["amount"] = 85,
					["fight"] = true,
				}, -- [3]
				{
					["e"] = "death",
					["t"] = 44,
					["who"] = "Zrza",
					["by"] = "Deviate Raptor",
					["spell"] = "melee",
					["fight"] = true,
				}, -- [4]
				{
					["e"] = "death",
					["t"] = 47,
					["who"] = "Kozel Mourningale",
					["env"] = "Falling",
					["amount"] = 300,
					["fight"] = true,
				}, -- [5]
				{
					["e"] = "calm",
					["t"] = 50,
				}, -- [6]
				{
					["e"] = "alive",
					["t"] = 200,
					["who"] = "Kozel Mourningale",
					["dead"] = 153,
				}, -- [7]
				{
					["e"] = "res",
					["t"] = 230,
					["who"] = "Johnie Rotking",
					["by"] = "Kozel Mourningale",
					["spell"] = "Rebirth",
				}, -- [8]
				{
					["e"] = "boss",
					["t"] = 900,
					["name"] = "Lady Anacondra",
					["how"] = "name",
					["shot"] = 1795540901,
				}, -- [9]
				{
					["e"] = "loot",
					["t"] = 910,
					["msg"] = "Johnie Rotking won: |cff0070dd|Hitem:6446::::::::20:::::::|h[Snakeskin Bag]|h|r",
				}, -- [10]
				{
					["e"] = "loot",
					["t"] = 911,
					["msg"] = "|HlootHistory:17966593|h[Loot]|h: Johnie Rotking receives loot: |cnIQ3:|Hitem:6446::::::::20:::::::|h[Snakeskin Bag]|h|r.",
				}, -- [10b]
				{
					["e"] = "loot",
					["t"] = 905,
					["msg"] = "Zrza has selected Need for: |cff0070dd|Hitem:6446::::::::20:::::::|h[Snakeskin Bag]|h|r",
				}, -- [11]
				{
					["e"] = "loot",
					["t"] = 911,
					["msg"] = "You receive loot: |cffffffff|Hitem:2589::::::::20:::::::|h[Linen Cloth]|h|r.",
				}, -- [12]
				{
					["e"] = "level",
					["t"] = 1000,
					["who"] = "Zrza",
					["level"] = 22,
				}, -- [13]
			},
		}, -- [1]
		{
			["zone"] = "Ragefire Chasm",
			["start"] = 1795600000,
			["me"] = "Kozel Mourningale",
			["party"] = {
			},
			["mobs"] = {
			},
			["events"] = {
				{
					["e"] = "leave",
					["t"] = 5,
				}, -- [1]
			},
		}, -- [2]
	},
}
