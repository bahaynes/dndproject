<script lang="ts">
	import { onMount } from 'svelte';
	import { auth } from '$lib/auth';
	import { api } from '$lib/api';
	import type { GameSessionWithPlayers, Mission } from '$lib/types';
	import PageHeader from '$lib/components/PageHeader.svelte';
	import LoadingSpinner from '$lib/components/LoadingSpinner.svelte';
	import Modal from '$lib/components/Modal.svelte';
	import { goto } from '$app/navigation';

	let sessions: GameSessionWithPlayers[] = [];
	let missions: Mission[] = [];
	let discoveredHexes: {
		id: number;
		q: number;
		r: number;
		terrain: string;
		linked_location_name?: string;
	}[] = [];
	let loading = true;
	let error = '';
	let success = '';

	// Create Session Form
	let showCreateSession = false;
	let sName = '';
	let sDesc = '';
	let sDate = '';
	let sMinPlayers = 4;
	let sMaxPlayers = 6;

	// Complete Session Modal
	let showCompleteModal = false;
	let completingSession: GameSessionWithPlayers | null = null;
	let cResult: 'success' | 'failure' = 'success';
	let cMissionId: number | null = null;
	let cHexId: number | null = null;
	let cGoldEarned = 0;
	let cXpEarned = 0;
	let cAar = '';
	let cCasualties: number[] = [];
	let completing = false;

	let dataLoaded = false;

	onMount(() => {
		if (!localStorage.getItem('accessToken')) goto('/dashboard');
	});

	$: if ($auth.isAuthenticated && $auth.user?.role === 'admin' && !dataLoaded) {
		dataLoaded = true;
		fetchSessions();
	}

	async function fetchSessions() {
		loading = true;
		try {
			const [sRes, mRes, mapRes] = await Promise.all([
				api('GET', '/sessions/'),
				api('GET', '/missions/').catch(() => []),
				api('GET', '/maps/').catch(() => [])
			]);
			sessions = sRes ?? [];
			missions = (mRes ?? []).filter((m: Mission) => !m.is_retired);
			discoveredHexes = (mapRes ?? []).flatMap((m: any) =>
				(m.hexes ?? []).filter((h: any) => h.is_discovered)
			);
		} catch (e) {
			error = 'Failed to load sessions.';
		} finally {
			loading = false;
		}
	}

	async function createSession() {
		error = '';
		try {
			await api('POST', '/sessions/', {
				name: sName,
				description: sDesc,
				session_date: sDate ? new Date(sDate).toISOString() : new Date().toISOString(),
				min_players: sMinPlayers,
				max_players: sMaxPlayers
			});
			success = 'Session slot scheduled.';
			showCreateSession = false;
			sName = '';
			sDesc = '';
			sDate = '';
			await fetchSessions();
		} catch (e) {
			error = 'Failed to create session.';
		}
	}

	async function forceConfirm(proposalId: number) {
		try {
			await api('POST', `/sessions/proposals/${proposalId}/force_confirm`);
			success = 'Session confirmed!';
			await fetchSessions();
		} catch (e) {
			error = 'Failed to confirm proposal.';
		}
	}

	async function vetoProposal(proposalId: number) {
		try {
			await api('POST', `/sessions/proposals/${proposalId}/veto`);
			success = 'Proposal vetoed.';
			await fetchSessions();
		} catch (e) {
			error = 'Failed to veto proposal.';
		}
	}

	async function kickPlayer(sessionId: number, charId: number) {
		try {
			await api('DELETE', `/sessions/${sessionId}/kick/${charId}`);
			success = 'Player removed from session.';
			await fetchSessions();
		} catch (e) {
			error = 'Failed to remove player.';
		}
	}

	async function cancelSession(sessionId: number) {
		error = '';
		try {
			await api('POST', `/sessions/${sessionId}/cancel`);
			success = 'Session slot cancelled.';
			await fetchSessions();
		} catch (e) {
			error = e instanceof Error ? e.message : 'Failed to cancel session.';
		}
	}

	function applyMissionRewards(missionId: number | null) {
		const m = missions.find((x) => x.id === missionId);
		const rewards = m?.rewards ?? [];
		cGoldEarned = rewards.reduce((sum, r) => sum + (r.gold ?? 0), 0);
		cXpEarned = rewards.reduce((sum, r) => sum + (r.xp ?? 0), 0);
	}

	function openCompleteModal(session: GameSessionWithPlayers) {
		completingSession = session;
		cResult = 'success';
		const topProposal = [...session.proposals]
			.filter((p) => p.status !== 'vetoed')
			.sort((a, b) => b.backers.length - a.backers.length)[0];
		cMissionId = session.confirmed_mission_id ?? topProposal?.mission_id ?? null;
		cHexId = session.confirmed_hex_id ?? topProposal?.hex_id ?? null;
		applyMissionRewards(cMissionId);
		cAar = '';
		cCasualties = [];
		showCompleteModal = true;
	}

	function toggleCasualty(charId: number) {
		if (cCasualties.includes(charId)) {
			cCasualties = cCasualties.filter((id) => id !== charId);
		} else {
			cCasualties = [...cCasualties, charId];
		}
	}

	async function submitComplete() {
		if (!completingSession) return;
		completing = true;
		error = '';
		try {
			await api('POST', `/sessions/${completingSession.id}/complete`, {
				result: cResult,
				mission_id: cMissionId,
				hex_id: cHexId,
				essence_earned: 0,
				gold_earned: cGoldEarned,
				xp_earned: cXpEarned,
				after_action_report: cAar || null,
				casualties: cCasualties
			});
			success = 'Session completed — Gold, XP, and Ledger updated.';
			showCompleteModal = false;
			await fetchSessions();
		} catch (e) {
			error = e instanceof Error ? e.message : 'Failed to complete session.';
		} finally {
			completing = false;
		}
	}
</script>

<PageHeader
	title="Manage Sessions"
	subtitle="Schedule game slots, confirm proposals, and distribute Gold & XP upon completion."
>
	<button slot="actions" class="btn btn-primary btn-sm" on:click={() => (showCreateSession = true)}>
		+ Schedule Slot
	</button>
</PageHeader>

{#if error}
	<div class="mb-4 alert text-sm alert-error">{error}</div>
{/if}
{#if success}
	<div class="mb-4 alert text-sm alert-success">{success}</div>
{/if}

{#if loading}
	<LoadingSpinner size="lg" />
{:else if sessions.length === 0}
	<div class="panel p-12 text-center text-sm text-base-content/60">No sessions scheduled yet.</div>
{:else}
	<div class="space-y-4">
		{#each sessions as session}
			<div class="panel overflow-hidden">
				<div class="flex flex-col md:flex-row">
					<div
						class="flex min-w-32 flex-col items-center justify-center border-b border-base-content/10 bg-base-300/60 p-4 text-center md:border-r md:border-b-0"
					>
						<span class="section-label">
							{new Date(session.session_date).toLocaleDateString('en-US', { month: 'short' })}
						</span>
						<span class="stat-num text-2xl font-semibold text-primary">
							{new Date(session.session_date).getDate()}
						</span>
						<span class="stat-num text-xs text-base-content/55">
							{new Date(session.session_date).getFullYear()}
						</span>
					</div>

					<div class="flex-1 space-y-4 p-5">
						<div class="flex items-start justify-between gap-2">
							<div>
								<h2 class="text-base font-semibold text-base-content">{session.name}</h2>
								{#if session.description}
									<p class="mt-0.5 text-xs text-base-content/65">{session.description}</p>
								{/if}
							</div>
							<span
								class="badge shrink-0 badge-sm {session.status === 'Completed'
									? 'badge-success'
									: session.status === 'Cancelled'
										? 'badge-error'
										: session.status === 'Confirmed'
											? 'badge-primary'
											: 'badge-outline'}"
							>
								{session.status}
							</span>
						</div>

						{#if session.status === 'Confirmed' && session.confirmed_mission}
							<div class="rounded-md border border-success/25 bg-success/5 p-3">
								<p class="section-label text-success">Confirmed Quest</p>
								<p class="text-sm font-semibold text-base-content">
									{session.confirmed_mission.name}
								</p>
								<div class="mt-2 flex flex-wrap gap-1.5">
									{#each session.players as p}
										<span class="badge gap-1.5 badge-ghost badge-sm">
											{p.name}
											<button
												class="text-error hover:underline"
												aria-label="Remove {p.name}"
												on:click={() => kickPlayer(session.id, p.id)}
											>
												×
											</button>
										</span>
									{/each}
								</div>
							</div>
						{:else if session.proposals.length > 0}
							<div class="grid grid-cols-1 gap-3 md:grid-cols-2">
								{#each session.proposals as proposal}
									<div class="rounded-md border border-base-content/10 bg-base-300/50 p-3">
										<div class="flex items-start justify-between gap-2">
											<div>
												<p class="text-sm font-medium text-base-content">
													{proposal.mission?.name ??
														(proposal.hex
															? `Explore Hex (${proposal.hex.q}, ${proposal.hex.r})`
															: 'Destination')}
												</p>
												<span class="stat-num text-xs text-base-content/60">
													{proposal.backers.length} votes
												</span>
											</div>
											<span class="badge badge-outline badge-xs">{proposal.status}</span>
										</div>
										<div class="mt-2.5 flex gap-2">
											<button
												class="btn btn-primary btn-xs"
												on:click={() => forceConfirm(proposal.id)}
											>
												Confirm
											</button>
											<button
												class="btn btn-outline btn-error btn-xs"
												on:click={() => vetoProposal(proposal.id)}
											>
												Veto
											</button>
										</div>
									</div>
								{/each}
							</div>
						{/if}

						{#if session.status !== 'Completed' && session.status !== 'Cancelled'}
							<div class="flex justify-end gap-2 border-t border-base-content/10 pt-3">
								<button class="btn btn-success btn-xs" on:click={() => openCompleteModal(session)}>
									Complete &amp; Award Rewards
								</button>
								<button
									class="btn btn-ghost text-error btn-xs"
									on:click={() => cancelSession(session.id)}
								>
									Cancel Slot
								</button>
							</div>
						{/if}
					</div>
				</div>
			</div>
		{/each}
	</div>
{/if}

<!-- Schedule Slot Modal -->
<Modal
	show={showCreateSession}
	title="Schedule Session Slot"
	onClose={() => (showCreateSession = false)}
>
	<div class="space-y-4">
		<div>
			<label for="s-name" class="mb-1 block text-xs font-medium text-base-content/75"
				>Session Title</label
			>
			<input
				id="s-name"
				type="text"
				bind:value={sName}
				class="input-bordered input w-full input-sm"
				placeholder="e.g. Friday Night Expedition"
			/>
		</div>
		<div class="grid grid-cols-2 gap-3">
			<div>
				<label for="s-min" class="mb-1 block text-xs font-medium text-base-content/75"
					>Min Players</label
				>
				<input
					id="s-min"
					type="number"
					bind:value={sMinPlayers}
					class="input-bordered stat-num input w-full input-sm"
				/>
			</div>
			<div>
				<label for="s-max" class="mb-1 block text-xs font-medium text-base-content/75"
					>Max Players</label
				>
				<input
					id="s-max"
					type="number"
					bind:value={sMaxPlayers}
					class="input-bordered stat-num input w-full input-sm"
				/>
			</div>
		</div>
		<div>
			<label for="s-date" class="mb-1 block text-xs font-medium text-base-content/75"
				>Date &amp; Time</label
			>
			<input
				id="s-date"
				type="datetime-local"
				bind:value={sDate}
				class="input-bordered input w-full input-sm"
			/>
		</div>
		<div>
			<label for="s-desc" class="mb-1 block text-xs font-medium text-base-content/75">Notes</label>
			<textarea
				id="s-desc"
				bind:value={sDesc}
				class="textarea-bordered textarea w-full text-sm"
				rows="3"
				placeholder="Session details or tier restrictions..."
			></textarea>
		</div>
	</div>
	<div slot="action">
		<button class="btn btn-ghost btn-sm" on:click={() => (showCreateSession = false)}>Cancel</button
		>
		<button class="btn btn-primary btn-sm" disabled={!sName.trim()} on:click={createSession}>
			Create Slot
		</button>
	</div>
</Modal>

<!-- Complete Session Modal -->
<Modal
	show={showCompleteModal}
	title="Complete Session — {completingSession?.name ?? ''}"
	onClose={() => (showCompleteModal = false)}
>
	{#if completingSession}
		<div class="space-y-4">
			<div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
				<div>
					<label for="c-mission" class="mb-1 block text-xs font-medium text-base-content/75">
						Quest Run (optional)
					</label>
					<select
						id="c-mission"
						class="select-bordered select w-full select-sm"
						bind:value={cMissionId}
						on:change={() => applyMissionRewards(cMissionId)}
					>
						<option value={null}>— None / Freeform —</option>
						{#each missions as m}
							<option value={m.id}>{m.name}</option>
						{/each}
					</select>
				</div>
				<div>
					<label for="c-hex" class="mb-1 block text-xs font-medium text-base-content/75">
						Hex Explored (optional)
					</label>
					<select id="c-hex" class="select-bordered select w-full select-sm" bind:value={cHexId}>
						<option value={null}>— None —</option>
						{#each discoveredHexes as h}
							<option value={h.id}
								>Hex ({h.q}, {h.r}) — {h.linked_location_name || h.terrain}</option
							>
						{/each}
					</select>
				</div>
			</div>

			<div>
				<span class="mb-1.5 block text-xs font-medium text-base-content/75">Outcome</span>
				<div class="flex gap-4">
					<label class="flex cursor-pointer items-center gap-2 text-sm">
						<input
							type="radio"
							class="radio radio-sm radio-success"
							bind:group={cResult}
							value="success"
						/>
						<span>Success</span>
					</label>
					<label class="flex cursor-pointer items-center gap-2 text-sm">
						<input
							type="radio"
							class="radio radio-sm radio-error"
							bind:group={cResult}
							value="failure"
						/>
						<span>Failure</span>
					</label>
				</div>
			</div>

			<div class="grid grid-cols-2 gap-3">
				<div>
					<label for="c-gold" class="mb-1 block text-xs font-medium text-base-content/75">
						Bonus Gold / Player (GP)
					</label>
					<input
						id="c-gold"
						type="number"
						min="0"
						bind:value={cGoldEarned}
						class="input-bordered stat-num input w-full input-sm"
					/>
				</div>
				<div>
					<label for="c-xp" class="mb-1 block text-xs font-medium text-base-content/75">
						Bonus XP / Player
					</label>
					<input
						id="c-xp"
						type="number"
						min="0"
						bind:value={cXpEarned}
						class="input-bordered stat-num input w-full input-sm"
					/>
				</div>
			</div>

			{#if completingSession.players.length > 0}
				<div>
					<span class="mb-1.5 block text-xs font-medium text-base-content/75">
						Casualties (mark as Dead)
					</span>
					<div class="flex flex-wrap gap-2">
						{#each completingSession.players as player}
							<label
								class="flex cursor-pointer items-center gap-1.5 rounded border border-base-content/15 px-2.5 py-1 text-xs"
							>
								<input
									type="checkbox"
									class="checkbox checkbox-xs checkbox-error"
									checked={cCasualties.includes(player.id)}
									on:change={() => toggleCasualty(player.id)}
								/>
								<span>{player.name}</span>
							</label>
						{/each}
					</div>
				</div>
			{/if}

			<div>
				<label for="c-aar" class="mb-1 block text-xs font-medium text-base-content/75">
					After-Action Report (optional)
				</label>
				<textarea
					id="c-aar"
					class="textarea-bordered textarea w-full text-sm"
					rows="3"
					bind:value={cAar}
					placeholder="Summary of events, faction consequences, and notable loot..."
				></textarea>
			</div>
		</div>
	{/if}
	<div slot="action">
		<button class="btn btn-ghost btn-sm" on:click={() => (showCompleteModal = false)}>Cancel</button
		>
		<button class="btn btn-sm btn-success" disabled={completing} on:click={submitComplete}>
			{completing ? 'Completing...' : 'Finalize & Award'}
		</button>
	</div>
</Modal>
