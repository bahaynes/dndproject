export interface GlobalUser {
	username: string;
	discord_id: string;
	avatar_url?: string;
}

export interface User {
	id: number;
	username: string;
	discord_id: string; // From backend
	email: string;
	role: 'player' | 'admin';
	is_active: boolean;
	active_character?: Character;
	characters: Character[];
	avatar_url?: string; // Add this too since backend returns it
}

export interface Character {
	id: number;
	name: string;
	description?: string;
	image_url?: string;
	character_sheet_url?: string;
	class_name?: string;
	level: number;
	status: 'Active' | 'Dead' | 'Benched';
	date_of_death?: string;
	missions_completed: number;
	owner_id: number;
	stats: CharacterStats;
	inventory: InventoryItem[];
	missions: Mission[];
	game_sessions: GameSession[];
}

export interface CharacterRosterEntry {
	id: number;
	name: string;
	class_name?: string;
	level: number;
	xp: number;
	status: 'Active' | 'Dead' | 'Benched';
	date_of_death?: string;
	missions_completed: number;
	owner_id: number;
	owner_username?: string;
}

export interface TownLocation {
	id: string;
	name: string;
	npc?: string | null;
	role?: string | null;
	description: string;
	services: string[];
	rumor?: string | null;
	x: number;
	y: number;
	link_path?: string | null;
}

export interface Ship {
	id: number;
	campaign_id: number;
	name: string;
	level: number;
	essence: number;
	motd?: string;
	starting_gold?: number;
	town_locations?: TownLocation[];
	status: 'nominal' | 'low' | 'critical';
	long_rest_cost: number;
	next_threshold: number | null;
	essence_to_next_level: number;
	created_at: string;
}

export interface LedgerEntry {
	id: number;
	campaign_id: number;
	session_id?: number;
	event_type: string;
	description: string;
	essence_delta: number;
	ship_snapshot?: Record<string, number>;
	created_at: string;
}

export interface CharacterStats {
	id: number;
	character_id: number;
	gold: number;
	xp: number;
	next_level_xp?: number | null;
}

export interface Item {
	id: number;
	name: string;
	description?: string;
}

export interface InventoryItem {
	id: number;
	quantity: number;
	item: Item;
}

export interface StoreItem {
	id: number;
	item_id: number;
	item: Item;
	price: number;
	quantity_available: number;
}

export interface Mission {
	id: number;
	name: string;
	description?: string;
	status: string;
	tier?: string;
	region?: string;
	last_run_date?: string;
	cooldown_days: number;
	is_retired: boolean;
	is_discoverable: boolean;
	prerequisite_id?: number;
	/** Foundry one-shot module that runs this mission, e.g. "oneshot-gilded-moth". Set via MCP. */
	foundry_module?: string | null;
	rewards: MissionReward[];
	players: Character[];
}

export interface MissionReward {
	id: number;
	item_id?: number;
	gold?: number;
	xp?: number;
	item?: Item;
	is_hidden: boolean;
	hint?: string;
}

export interface GameSession {
	id: number;
	name: string;
	description?: string;
	session_date: string; // ISO 8601 date string
	status: 'Open' | 'Contested' | 'Confirmed' | 'Completed' | 'Cancelled';
	after_action_report?: string;
	min_players: number;
	max_players: number;
	players: Character[];
	confirmed_mission_id?: number;
}

export interface HexInSession {
	id: number;
	q: number;
	r: number;
	terrain: string;
	linked_location_name?: string;
}

export interface CharacterInGameSession {
	id: number;
	name: string;
	class_name?: string;
	level?: number;
	description?: string;
	image_url?: string;
	owner_id: number;
}

export interface SessionProposal {
	id: number;
	session_id: number;
	mission_id?: number;
	hex_id?: number;
	proposed_by_id: number;
	status: 'proposed' | 'confirmed' | 'dismissed' | 'vetoed';
	mission?: Mission;
	hex?: HexInSession;
	backers: CharacterInGameSession[];
}

export interface GameSessionWithPlayers {
	id: number;
	name: string;
	description?: string;
	session_date: string;
	status: string;
	after_action_report?: string;
	field_report?: string;
	result?: string;
	essence_earned?: number;
	min_players: number;
	max_players: number;
	players: CharacterInGameSession[];
	proposals: SessionProposal[];
	confirmed_mission_id?: number;
	confirmed_mission?: Mission;
	confirmed_hex_id?: number;
	confirmed_hex?: HexInSession;
}

export interface PublicSessionTeaser {
	id: number;
	name: string;
	session_date: string;
	status: string;
	seats_taken: number;
	max_players: number;
	open_seats: number;
	confirmed_mission_name?: string | null;
}

export interface PublicFactionTeaser {
	faction_name: string;
	color?: string | null;
	description?: string | null;
}

export interface PublicWorldStats {
	active_characters: number;
	discovered_hexes: number;
	completed_sessions: number;
	upcoming_sessions: number;
}

export interface PublicLandingPage {
	slug: string;
	campaign_name: string;
	title: string;
	tagline?: string | null;
	hero_image_url?: string | null;
	hero_image_alt?: string | null;
	body_markdown?: string | null;
	discord_invite_url?: string | null;
	show_upcoming_sessions: boolean;
	show_factions: boolean;
	show_world_stats: boolean;
	show_how_it_works: boolean;
	upcoming_sessions: PublicSessionTeaser[];
	factions: PublicFactionTeaser[];
	world_stats?: PublicWorldStats | null;
	cards?: PublicLandingCard[];
	map?: PublicLandingMap | null;
	updated_at: string;
}

export type LandingSection = 'people' | 'places' | 'gallery' | 'projects';
export type LandingMapLayer = 'topo' | 'satellite';

export interface PublicLandingCard {
	id: number;
	section: LandingSection;
	title: string;
	subtitle?: string | null;
	body?: string | null;
	image_url?: string | null;
	image_alt?: string | null;
	goal_gp?: number | null;
	funded_gp?: number | null;
}

export interface PublicMapPin {
	card_id: number;
	title: string;
	x: number;
	y: number;
	image_url?: string | null;
}

export interface PublicLandingMap {
	name: string;
	layer: LandingMapLayer;
	image_url: string;
	bounds: { min_x: number; min_y: number; max_x: number; max_y: number };
	hex_size: number;
	pins: PublicMapPin[];
}

export interface LandingCardAdmin {
	id: number;
	section: LandingSection;
	title: string;
	subtitle?: string | null;
	body?: string | null;
	has_image: boolean;
	image_alt?: string | null;
	location_name?: string | null;
	sort_order: number;
	goal_gp?: number | null;
	funded_gp?: number | null;
	updated_at?: string | null;
}

export interface LandingMapOption {
	id: number;
	name: string;
	has_topo: boolean;
	has_satellite: boolean;
	location_names: string[];
}

export interface LandingPageAdminConfig {
	campaign_id: number;
	campaign_name: string;
	slug?: string | null;
	is_published: boolean;
	is_primary: boolean;
	title?: string | null;
	tagline?: string | null;
	has_hero_image: boolean;
	public_hero_image_url?: string | null;
	hero_image_alt?: string | null;
	body_markdown?: string | null;
	discord_invite_url?: string | null;
	show_upcoming_sessions: boolean;
	show_factions: boolean;
	show_world_stats: boolean;
	show_how_it_works: boolean;
	current_primary_campaign_name?: string | null;
	featured_map_id?: number | null;
	featured_map_layer?: LandingMapLayer | null;
	available_maps?: LandingMapOption[];
	cards?: LandingCardAdmin[];
	updated_at?: string | null;
}
