<script lang="ts">
	import { api } from '$lib/api';
	import { auth } from '$lib/auth';
	import { onMount } from 'svelte';
	import type { Ship } from '$lib/types';
	import PageHeader from '$lib/components/PageHeader.svelte';
	import LoadingSpinner from '$lib/components/LoadingSpinner.svelte';

	interface DiscordRoleOption {
		id: string;
		name: string;
		color: number;
	}

	interface CampaignMember {
		id: number;
		username: string;
		discord_id: string;
		avatar_url?: string | null;
		role: 'admin' | 'player' | string;
		is_active: boolean;
	}

	let settings: Ship | null = null;
	let loading = true;
	let saving = false;
	let seeding = false;
	let saveMsg = '';
	let saveError = '';
	let seedMsg = '';

	// Discord Roles & Members
	let discordRoles: DiscordRoleOption[] = [];
	let dmRoleId = '';
	let playerRoleId = '';
	let botConnected = false;
	let botInviteUrl = '';
	let copiedBotInvite = false;
	let rolesWarning = '';
	let savingRoles = false;
	let rolesMsg = '';
	let rolesError = '';
	let members: CampaignMember[] = [];
	let updatingMemberId: number | null = null;
	let membersError = '';

	// World Import / Export
	let exporting = false;
	let importing = false;
	let importMode: 'merge' | 'replace' = 'merge';
	let importPreview: {
		world_name: string;
		factions: number;
		items: number;
		missions: number;
		maps: number;
		hexes: number;
		raw: unknown;
	} | null = null;
	let worldMsg = '';
	let worldError = '';

	interface WorldPreset {
		slug: string;
		world_name: string;
		hub_name?: string | null;
		summary?: string | null;
		factions: number;
		items: number;
		missions: number;
		maps: number;
		hexes: number;
	}

	let presets: WorldPreset[] = [];
	let selectedPreset = 'baseline_world';

	// Form
	let editName = '';
	let editMotd = '';
	let editStartingGold = 0;

	$: activePreset = presets.find((p) => p.slug === selectedPreset) ?? presets[0] ?? null;

	onMount(loadSettings);

	async function loadSettings() {
		loading = true;
		try {
			const [shipRes, presetsRes, rolesRes, membersRes, botInviteRes] = await Promise.all([
				api('GET', '/ship/'),
				api('GET', '/admin/presets').catch(() => []),
				api('GET', '/campaigns/current/discord-roles').catch(() => null),
				api('GET', '/campaigns/current/members').catch(() => []),
				api('GET', '/campaigns/bot-invite-url').catch(() => null)
			]);
			settings = shipRes;
			editName = settings!.name;
			editMotd = settings!.motd ?? '';
			editStartingGold = settings!.starting_gold ?? 0;
			presets = Array.isArray(presetsRes) ? presetsRes : [];
			if (presets.length > 0 && !presets.some((p) => p.slug === selectedPreset)) {
				selectedPreset = presets[0].slug;
			}
			if (rolesRes) {
				discordRoles = Array.isArray(rolesRes.roles) ? rolesRes.roles : [];
				dmRoleId = rolesRes.dm_role_id ?? '';
				playerRoleId = rolesRes.player_role_id ?? '';
				botConnected = Boolean(rolesRes.bot_connected);
				rolesWarning = rolesRes.warning ?? '';
			}
			botInviteUrl = typeof botInviteRes?.url === 'string' ? botInviteRes.url : '';
			members = Array.isArray(membersRes) ? membersRes : [];
		} catch (e) {}
		loading = false;
	}

	async function copyBotInviteUrl() {
		if (!botInviteUrl || !navigator?.clipboard) return;
		try {
			await navigator.clipboard.writeText(botInviteUrl);
			copiedBotInvite = true;
			setTimeout(() => {
				copiedBotInvite = false;
			}, 2000);
		} catch (e) {
			// Ignore clipboard errors in restricted contexts
		}
	}

	async function saveDiscordRoles() {
		savingRoles = true;
		rolesMsg = '';
		rolesError = '';
		try {
			await api('PUT', '/campaigns/current/roles', {
				dm_role_id: dmRoleId || null,
				player_role_id: playerRoleId || null
			});
			rolesMsg = 'Discord role mapping saved.';
		} catch (e) {
			rolesError = e instanceof Error ? e.message : 'Failed to save Discord roles.';
		}
		savingRoles = false;
	}

	async function toggleMemberRole(member: CampaignMember) {
		const nextRole = member.role === 'admin' ? 'player' : 'admin';
		updatingMemberId = member.id;
		membersError = '';
		try {
			const updated: CampaignMember = await api(
				'PUT',
				`/campaigns/current/members/${member.id}/role`,
				{ role: nextRole }
			);
			members = members.map((m) => (m.id === updated.id ? updated : m));
		} catch (e) {
			membersError = e instanceof Error ? e.message : 'Failed to update member role.';
		}
		updatingMemberId = null;
	}

	async function saveSettings() {
		saving = true;
		saveMsg = '';
		saveError = '';
		try {
			settings = await api('PUT', '/ship/', {
				name: editName,
				level: settings?.level ?? 1,
				essence: settings?.essence ?? 0,
				motd: editMotd || null,
				starting_gold: editStartingGold ?? 0
			});
			saveMsg = 'Campaign settings saved.';
		} catch (e) {
			saveError = e instanceof Error ? e.message : 'Failed to save.';
		}
		saving = false;
	}

	async function seedStarterData() {
		seeding = true;
		seedMsg = '';
		saveError = '';
		try {
			const res = await api('POST', `/admin/seed?preset=${encodeURIComponent(selectedPreset)}`);
			seedMsg = `Loaded "${res.world_name}": ${res.factions_created} factions, ${res.items_created} items, ${res.missions_created} quests, ${res.hexes_upserted} hexes.`;
			await loadSettings();
		} catch (e) {
			saveError = e instanceof Error ? e.message : 'Failed to load starter world.';
		}
		seeding = false;
	}

	async function exportWorld() {
		exporting = true;
		worldMsg = '';
		worldError = '';
		try {
			const bundle = await api('GET', '/admin/world/export');
			const slug = (bundle.world_name || 'world')
				.toLowerCase()
				.replace(/[^a-z0-9]+/g, '-')
				.replace(/^-|-$/g, '');
			const blob = new Blob([JSON.stringify(bundle, null, 2)], { type: 'application/json' });
			const url = URL.createObjectURL(blob);
			const a = document.createElement('a');
			a.href = url;
			a.download = `${slug || 'world'}.world.json`;
			document.body.appendChild(a);
			a.click();
			a.remove();
			URL.revokeObjectURL(url);
			worldMsg = `Exported "${bundle.world_name}".`;
		} catch (e) {
			worldError = e instanceof Error ? e.message : 'Failed to export world.';
		}
		exporting = false;
	}

	async function handleFileSelect(event: Event) {
		worldMsg = '';
		worldError = '';
		importPreview = null;
		const input = event.target as HTMLInputElement;
		const file = input.files?.[0];
		if (!file) return;
		try {
			const text = await file.text();
			const parsed = JSON.parse(text);
			if (!parsed || typeof parsed.world_name !== 'string') {
				throw new Error('Invalid world bundle: missing "world_name".');
			}
			const maps = Array.isArray(parsed.maps) ? parsed.maps : [];
			const hexCount = maps.reduce(
				(sum: number, m: { hexes?: unknown[] }) =>
					sum + (Array.isArray(m.hexes) ? m.hexes.length : 0),
				0
			);
			importPreview = {
				world_name: parsed.world_name,
				factions: Array.isArray(parsed.factions) ? parsed.factions.length : 0,
				items: Array.isArray(parsed.items) ? parsed.items.length : 0,
				missions: Array.isArray(parsed.missions) ? parsed.missions.length : 0,
				maps: maps.length,
				hexes: hexCount,
				raw: parsed
			};
		} catch (e) {
			worldError = e instanceof Error ? e.message : 'Could not parse JSON file.';
		}
	}

	async function importWorld() {
		if (!importPreview) return;
		importing = true;
		worldMsg = '';
		worldError = '';
		try {
			const res = await api('POST', '/admin/world/import', {
				bundle: importPreview.raw,
				mode: importMode
			});
			worldMsg = `Imported "${res.world_name}" (${res.mode}): ${res.factions_created + res.factions_updated} factions, ${res.items_created + res.items_updated} items, ${res.missions_created + res.missions_updated} quests, ${res.hexes_upserted} hexes.`;
			importPreview = null;
			await loadSettings();
		} catch (e) {
			worldError = e instanceof Error ? e.message : 'Failed to import world.';
		}
		importing = false;
	}
</script>

<PageHeader
	title="Campaign Settings"
	subtitle="Configure the DM bulletin (MOTD) shown on the Dashboard or seed starter quests and factions."
/>

{#if loading}
	<LoadingSpinner size="lg" />
{:else}
	<div class="grid grid-cols-1 gap-6 lg:grid-cols-2">
		<section class="panel space-y-4 p-5">
			<h2 class="text-base font-semibold text-base-content">Bulletin &amp; Display</h2>

			<div>
				<label for="camp-hub-name" class="mb-1 block text-xs font-medium text-base-content/75">
					Hub / Base Name
				</label>
				<input
					id="camp-hub-name"
					class="input-bordered input w-full input-sm"
					bind:value={editName}
					placeholder="e.g. Crossroads Keep"
				/>
			</div>

			<div>
				<label for="camp-motd" class="mb-1 block text-xs font-medium text-base-content/75">
					DM Bulletin (MOTD)
				</label>
				<textarea
					id="camp-motd"
					class="textarea-bordered textarea w-full text-sm"
					rows="3"
					bind:value={editMotd}
					placeholder="Announcement shown to all players on the Dashboard..."
				></textarea>
			</div>

			<div>
				<label for="camp-starting-gold" class="mb-1 block text-xs font-medium text-base-content/75">
					Starting Gold (GP) for new characters
				</label>
				<input
					id="camp-starting-gold"
					type="number"
					min="0"
					step="1"
					class="input-bordered input w-full input-sm"
					bind:value={editStartingGold}
				/>
			</div>

			{#if saveMsg}
				<div class="alert text-xs alert-success">{saveMsg}</div>
			{/if}
			{#if saveError}
				<div class="alert text-xs alert-error">{saveError}</div>
			{/if}

			<div class="flex justify-end">
				<button class="btn btn-primary btn-sm" on:click={saveSettings} disabled={saving}>
					{saving ? 'Saving...' : 'Save Settings'}
				</button>
			</div>
		</section>

		<section class="panel space-y-4 p-5">
			<h2 class="text-base font-semibold text-base-content">Starter World Presets</h2>
			<p class="text-xs leading-relaxed text-base-content/70">
				Choose a starting premise for this campaign. Uses non-destructive merge—safe to run multiple
				times.
			</p>
			{#if presets.length > 0}
				<div>
					<label for="starter-preset" class="mb-1 block text-xs font-medium text-base-content/75">
						World Premise
					</label>
					<select
						id="starter-preset"
						class="select-bordered select w-full select-sm"
						bind:value={selectedPreset}
					>
						{#each presets as preset}
							<option value={preset.slug}>{preset.world_name}</option>
						{/each}
					</select>
				</div>
				{#if activePreset}
					<div
						class="space-y-2 rounded-lg border border-base-content/10 bg-base-200/40 p-3 text-xs"
					>
						{#if activePreset.summary}
							<p class="leading-relaxed text-base-content/80">{activePreset.summary}</p>
						{/if}
						<div class="flex flex-wrap gap-1.5 text-base-content/70">
							{#if activePreset.hub_name}
								<span class="badge badge-ghost badge-sm">Hub: {activePreset.hub_name}</span>
							{/if}
							<span class="badge badge-ghost badge-sm">{activePreset.factions} factions</span>
							<span class="badge badge-ghost badge-sm">{activePreset.items} items</span>
							<span class="badge badge-ghost badge-sm">{activePreset.missions} quests</span>
							<span class="badge badge-ghost badge-sm">{activePreset.hexes} hexes</span>
						</div>
					</div>
				{/if}
			{/if}
			{#if seedMsg}
				<div class="alert text-xs alert-success">{seedMsg}</div>
			{/if}
			<div>
				<button
					class="btn btn-outline btn-primary btn-sm"
					on:click={seedStarterData}
					disabled={seeding}
				>
					{seeding ? 'Loading Starter World...' : 'Load Starter World'}
				</button>
			</div>
		</section>
	</div>

	<section class="panel mt-6 space-y-4 p-5">
		<div class="flex flex-wrap items-center justify-between gap-3">
			<div>
				<h2 class="text-base font-semibold text-base-content">World Import / Export</h2>
				<p class="text-xs text-base-content/70">
					Back up or move your hub, factions, store catalog, quests, and hex maps between campaigns
					as a portable <code>.world.json</code> bundle. Characters and session logs are never overwritten.
				</p>
			</div>
			<button class="btn btn-outline btn-sm" on:click={exportWorld} disabled={exporting}>
				{exporting ? 'Exporting...' : 'Export World (.json)'}
			</button>
		</div>

		<div class="divider my-1"></div>

		<div class="grid grid-cols-1 gap-4 md:grid-cols-2 md:items-end">
			<div>
				<label for="world-import-file" class="mb-1 block text-xs font-medium text-base-content/75">
					Import World File (.json)
				</label>
				<input
					id="world-import-file"
					type="file"
					accept=".json,application/json"
					class="file-input-bordered file-input w-full file-input-sm"
					on:change={handleFileSelect}
				/>
			</div>

			<div>
				<label for="world-import-mode" class="mb-1 block text-xs font-medium text-base-content/75">
					Import Mode
				</label>
				<select
					id="world-import-mode"
					class="select-bordered select w-full select-sm"
					bind:value={importMode}
				>
					<option value="merge">Merge (Upsert by name, keep existing records)</option>
					<option value="replace"
						>Replace World (Clear old world, keep characters &amp; sessions)</option
					>
				</select>
			</div>
		</div>

		{#if importPreview}
			<div class="space-y-2 rounded-lg border border-primary/30 bg-base-200/60 p-3 text-xs">
				<div class="flex flex-wrap items-center justify-between gap-2">
					<span class="font-semibold text-base-content"
						>Ready to import: {importPreview.world_name}</span
					>
					<button class="btn btn-primary btn-xs" on:click={importWorld} disabled={importing}>
						{importing
							? 'Importing...'
							: `Confirm ${importMode === 'replace' ? 'Replace' : 'Merge'} Import`}
					</button>
				</div>
				<div class="flex flex-wrap gap-2 text-base-content/75">
					<span class="badge badge-ghost badge-sm">{importPreview.factions} factions</span>
					<span class="badge badge-ghost badge-sm">{importPreview.items} items</span>
					<span class="badge badge-ghost badge-sm">{importPreview.missions} quests</span>
					<span class="badge badge-ghost badge-sm"
						>{importPreview.maps} maps ({importPreview.hexes} hexes)</span
					>
				</div>
			</div>
		{/if}

		{#if worldMsg}
			<div class="alert text-xs alert-success">{worldMsg}</div>
		{/if}
		{#if worldError}
			<div class="alert text-xs alert-error">{worldError}</div>
		{/if}
	</section>

	<div class="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-2">
		<section class="panel space-y-4 p-5">
			<div>
				<h2 class="text-base font-semibold text-base-content">Discord Role Mapping</h2>
				<p class="text-xs text-base-content/70">
					Choose which Discord server roles map to Campaign Admin (DM/GM) and Player when members
					join. Site admins are always DMs. With no player role set, any member of the server can
					join as a player.
				</p>
			</div>

			{#if rolesWarning}
				<div class="alert text-xs alert-warning">{rolesWarning}</div>
			{/if}

			{#if botInviteUrl}
				<div
					class="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-base-content/15 bg-base-200/50 p-3 text-xs"
				>
					<div class="space-y-0.5">
						<p class="font-semibold text-base-content">
							{botConnected ? 'Discord Bot Connected' : 'Optional: Invite the Discord Bot'}
						</p>
						<p class="text-base-content/70">
							{botConnected
								? 'Share or reuse the invite link to add the bot to another server.'
								: 'Unlocks role dropdowns here, automatic GM/DM role matching, and co-DM MCP OAuth.'}
						</p>
					</div>
					<div class="flex flex-wrap items-center gap-2">
						<a
							href={botInviteUrl}
							target="_blank"
							rel="noopener noreferrer"
							class="btn btn-outline btn-xs btn-primary"
						>
							Invite Bot to Discord
						</a>
						<button type="button" class="btn btn-ghost btn-xs" on:click={copyBotInviteUrl}>
							{copiedBotInvite ? 'Copied!' : 'Copy Link'}
						</button>
					</div>
				</div>
			{/if}

			{#if botConnected}
				<div>
					<label for="dm-role-select" class="mb-1 block text-xs font-medium text-base-content/75">
						DM / Admin Role
					</label>
					<select
						id="dm-role-select"
						class="select-bordered select w-full select-sm"
						bind:value={dmRoleId}
					>
						<option value="">Auto (match GM / DM role name)</option>
						{#each discordRoles as role}
							<option value={role.id}>@{role.name}</option>
						{/each}
					</select>
				</div>

				<div>
					<label
						for="player-role-select"
						class="mb-1 block text-xs font-medium text-base-content/75"
					>
						Player Role
					</label>
					<select
						id="player-role-select"
						class="select-bordered select w-full select-sm"
						bind:value={playerRoleId}
					>
						<option value="">Any server member</option>
						{#each discordRoles as role}
							<option value={role.id}>@{role.name}</option>
						{/each}
					</select>
				</div>
			{:else}
				<div>
					<label for="dm-role-input" class="mb-1 block text-xs font-medium text-base-content/75">
						DM / Admin Role ID
					</label>
					<input
						id="dm-role-input"
						type="text"
						class="input-bordered input w-full input-sm"
						placeholder="Leave blank: only site admins are DMs"
						bind:value={dmRoleId}
					/>
				</div>

				<div>
					<label
						for="player-role-input"
						class="mb-1 block text-xs font-medium text-base-content/75"
					>
						Player Role ID
					</label>
					<input
						id="player-role-input"
						type="text"
						class="input-bordered input w-full input-sm"
						placeholder="Leave blank: any server member can join"
						bind:value={playerRoleId}
					/>
				</div>
				<p class="text-xs text-base-content/60">
					To copy a role ID: turn on Discord's User Settings → Advanced → Developer Mode, open the
					profile of someone with the role, right-click the role and choose Copy Role ID.
				</p>
			{/if}

			{#if rolesMsg}
				<div class="alert text-xs alert-success">{rolesMsg}</div>
			{/if}
			{#if rolesError}
				<div class="alert text-xs alert-error">{rolesError}</div>
			{/if}

			<div>
				<button class="btn btn-primary btn-sm" on:click={saveDiscordRoles} disabled={savingRoles}>
					{savingRoles ? 'Saving...' : 'Save Role Mapping'}
				</button>
			</div>
		</section>

		<section class="panel space-y-4 p-5">
			<div>
				<h2 class="text-base font-semibold text-base-content">Campaign Members</h2>
				<p class="text-xs text-base-content/70">
					Promote trusted players to Campaign Admin or demote admins back to Player.
				</p>
			</div>

			{#if membersError}
				<div class="alert text-xs alert-error">{membersError}</div>
			{/if}

			{#if members.length === 0}
				<p class="text-xs text-base-content/60">No members found in this campaign.</p>
			{:else}
				<div class="divide-y divide-base-content/10">
					{#each members as member (member.id)}
						<div class="flex items-center justify-between gap-3 py-2.5">
							<div class="min-w-0">
								<p class="truncate text-sm font-medium text-base-content">
									{member.username}
									{#if $auth.user?.id === member.id}
										<span class="ml-1 text-xs text-base-content/50">(you)</span>
									{/if}
								</p>
								<span
									class="badge badge-xs {member.role === 'admin' ? 'badge-primary' : 'badge-ghost'}"
								>
									{member.role}
								</span>
							</div>
							<button
								class="btn btn-outline btn-xs"
								disabled={updatingMemberId === member.id || $auth.user?.id === member.id}
								on:click={() => toggleMemberRole(member)}
							>
								{#if updatingMemberId === member.id}
									Updating...
								{:else if member.role === 'admin'}
									Demote to Player
								{:else}
									Promote to Admin
								{/if}
							</button>
						</div>
					{/each}
				</div>
			{/if}
		</section>
	</div>
{/if}
