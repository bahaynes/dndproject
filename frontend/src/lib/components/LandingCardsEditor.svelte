<script lang="ts">
	import { createEventDispatcher } from 'svelte';
	import { api } from '$lib/api';
	import { API_BASE_URL } from '$lib/config';
	import type { LandingCardAdmin, LandingPageAdminConfig, LandingSection } from '$lib/types';

	export let cards: LandingCardAdmin[] = [];
	/** Hex location names on the featured map, offered for place pins. */
	export let locationNames: string[] = [];
	export let getToken: () => string | null;
	/** Card id -> object URL of its current image. The parent owns them (the preview outlives this editor) and revokes them. */
	export let imageUrls: Record<number, string> = {};

	const dispatch = createEventDispatcher<{ updated: LandingPageAdminConfig }>();

	const SECTIONS: { id: LandingSection; label: string; hint: string }[] = [
		{ id: 'people', label: 'People', hint: 'Portraits of key NPCs.' },
		{ id: 'places', label: 'Places', hint: 'Towns and crests. Name a map location to pin it.' },
		{ id: 'gallery', label: 'Gallery', hint: 'Wide scene art with a caption.' },
		{
			id: 'projects',
			label: 'Build board',
			hint: 'Town projects with a gold goal. Subtitle = who funded it, text = what it unlocks.'
		}
	];

	type Draft = {
		section: LandingSection;
		title: string;
		subtitle: string;
		body: string;
		image_alt: string;
		location_name: string;
		sort_order: number;
		goal_gp: number | null;
		funded_gp: number | null;
	};

	let drafts: Record<number, Draft> = {};
	let files: Record<number, File | null> = {};
	let busy: Record<number, boolean> = {};
	let errors: Record<number, string> = {};
	let loadedVersions: Record<number, string> = {};
	/** Server version each draft was built from, so edits survive unrelated refreshes. */
	let draftVersions: Record<number, string> = {};
	let newCard: Draft = blankDraft('people');
	let creating = false;
	let createError = '';

	function blankDraft(section: LandingSection): Draft {
		return {
			section,
			title: '',
			subtitle: '',
			body: '',
			image_alt: '',
			location_name: '',
			sort_order: 0,
			goal_gp: null,
			funded_gp: null
		};
	}

	function toDraft(c: LandingCardAdmin): Draft {
		return {
			section: c.section,
			title: c.title,
			subtitle: c.subtitle ?? '',
			body: c.body ?? '',
			image_alt: c.image_alt ?? '',
			location_name: c.location_name ?? '',
			sort_order: c.sort_order,
			goal_gp: c.goal_gp ?? null,
			funded_gp: c.funded_gp ?? null
		};
	}

	function payload(d: Draft) {
		return {
			section: d.section,
			title: d.title.trim(),
			subtitle: d.subtitle.trim() || null,
			body: d.body.trim() || null,
			image_alt: d.image_alt.trim() || null,
			location_name: d.section === 'places' ? d.location_name.trim() || null : null,
			sort_order: Number(d.sort_order) || 0,
			goal_gp: d.section === 'projects' ? Number(d.goal_gp) || null : null,
			funded_gp: d.section === 'projects' ? Number(d.funded_gp) || 0 : null
		};
	}

	// Keep a draft per card; reset it when the server copy changes.
	$: syncDrafts(cards);
	function syncDrafts(list: LandingCardAdmin[]) {
		const next: Record<number, Draft> = {};
		for (const c of list) {
			const stamp = c.updated_at ?? '';
			next[c.id] = draftVersions[c.id] === stamp && drafts[c.id] ? drafts[c.id] : toDraft(c);
			draftVersions[c.id] = stamp;
		}
		drafts = next;
		void syncImages(list);
	}

	async function syncImages(list: LandingCardAdmin[]) {
		const token = getToken();
		for (const c of list) {
			const stamp = c.updated_at ?? '';
			if (loadedVersions[c.id] === stamp) continue;
			loadedVersions[c.id] = stamp;
			if (imageUrls[c.id]) URL.revokeObjectURL?.(imageUrls[c.id]);
			delete imageUrls[c.id];
			imageUrls = imageUrls;
			if (!c.has_image || !token || typeof URL.createObjectURL !== 'function') continue;
			try {
				const res = await fetch(`${API_BASE_URL}/landing/current/cards/${c.id}/image`, {
					headers: { Authorization: `Bearer ${token}` }
				});
				const blob = res.ok ? await res.blob() : null;
				// A newer version started loading while this one was in flight.
				if (!blob || loadedVersions[c.id] !== stamp) continue;
				if (imageUrls[c.id]) URL.revokeObjectURL?.(imageUrls[c.id]);
				imageUrls = { ...imageUrls, [c.id]: URL.createObjectURL(blob) };
			} catch {
				// Preview only
			}
		}
	}

	async function run(id: number, fn: () => Promise<LandingPageAdminConfig>) {
		busy = { ...busy, [id]: true };
		errors = { ...errors, [id]: '' };
		try {
			dispatch('updated', await fn());
		} catch (e) {
			errors = { ...errors, [id]: e instanceof Error ? e.message : 'Request failed.' };
		} finally {
			busy = { ...busy, [id]: false };
		}
	}

	function saveCard(id: number) {
		if (!drafts[id].title.trim()) {
			errors = { ...errors, [id]: 'Title is required.' };
			return;
		}
		run(id, () => api('PUT', `/landing/current/cards/${id}`, payload(drafts[id])));
	}

	function deleteCard(id: number) {
		run(id, () => api('DELETE', `/landing/current/cards/${id}`));
	}

	function removeImage(id: number) {
		run(id, () => api('DELETE', `/landing/current/cards/${id}/image`));
	}

	function uploadImage(id: number) {
		const file = files[id];
		const token = getToken();
		if (!file || !token) return;
		run(id, async () => {
			const form = new FormData();
			form.append('file', file);
			const res = await fetch(`${API_BASE_URL}/landing/current/cards/${id}/image`, {
				method: 'POST',
				headers: { Authorization: `Bearer ${token}` },
				body: form
			});
			if (!res.ok) {
				const err = await res.json().catch(() => ({}));
				throw new Error(err.detail ?? `Upload failed (${res.status}).`);
			}
			files = { ...files, [id]: null };
			return res.json();
		});
	}

	async function createCard() {
		if (!newCard.title.trim()) {
			createError = 'Title is required.';
			return;
		}
		creating = true;
		createError = '';
		try {
			const sameSection = cards.filter((c) => c.section === newCard.section);
			const order = sameSection.length ? Math.max(...sameSection.map((c) => c.sort_order)) + 1 : 0;
			const updated: LandingPageAdminConfig = await api('POST', '/landing/current/cards', {
				...payload(newCard),
				sort_order: order
			});
			dispatch('updated', updated);
			newCard = blankDraft(newCard.section);
		} catch (e) {
			createError = e instanceof Error ? e.message : 'Failed to add card.';
		} finally {
			creating = false;
		}
	}
</script>

<fieldset class="panel space-y-5 p-5">
	<legend class="section-label px-1">People, Places, Gallery &amp; Build Board</legend>
	<p class="text-xs text-base-content/60">
		Image cards shown on the public page. Each card saves on its own; images are scaled to 1024px
		and keep transparency, so crests can be cut-out PNGs.
	</p>

	{#if locationNames.length}
		<datalist id="landing-location-names">
			{#each locationNames as name (name)}<option value={name}></option>{/each}
		</datalist>
	{/if}

	{#each SECTIONS as section (section.id)}
		{@const sectionCards = cards.filter((c) => c.section === section.id)}
		<div class="space-y-3">
			<h3 class="text-sm font-semibold text-base-content">
				{section.label}
				<span class="font-normal text-base-content/55">— {section.hint}</span>
			</h3>
			{#if sectionCards.length === 0}
				<p class="text-xs text-base-content/50">None yet.</p>
			{/if}
			{#each sectionCards as card (card.id)}
				{#if drafts[card.id]}
					<div
						class="grid grid-cols-1 gap-3 rounded-md border border-base-content/10 bg-base-300/30 p-3 sm:grid-cols-[96px_1fr]"
						data-testid="landing-card-{card.id}"
					>
						<div
							class="flex h-24 w-24 items-center justify-center overflow-hidden rounded bg-base-300 text-xs text-base-content/40"
						>
							{#if imageUrls[card.id]}
								<img src={imageUrls[card.id]} alt="" class="h-full w-full object-contain" />
							{:else}
								No image
							{/if}
						</div>
						<div class="space-y-2">
							<div class="grid grid-cols-1 gap-2 sm:grid-cols-[1fr_1fr_80px]">
								<input
									aria-label="Title"
									class="input-bordered input input-sm"
									maxlength="120"
									bind:value={drafts[card.id].title}
								/>
								<input
									aria-label="Subtitle"
									class="input-bordered input input-sm"
									maxlength="160"
									placeholder={card.section === 'projects'
										? 'Funded by (character names)'
										: 'Subtitle (role, motto…)'}
									bind:value={drafts[card.id].subtitle}
								/>
								<input
									aria-label="Order"
									type="number"
									class="input-bordered input input-sm"
									bind:value={drafts[card.id].sort_order}
								/>
							</div>
							<textarea
								aria-label="Text"
								rows="2"
								maxlength="2000"
								placeholder={card.section === 'projects'
									? 'What it unlocks'
									: 'A line or two for the card'}
								class="textarea-bordered textarea w-full text-sm"
								bind:value={drafts[card.id].body}
							></textarea>
							<div class="grid grid-cols-1 gap-2 sm:grid-cols-2">
								<input
									aria-label="Image alt text"
									class="input-bordered input input-sm"
									maxlength="200"
									placeholder="Image alt text"
									bind:value={drafts[card.id].image_alt}
								/>
								{#if card.section === 'projects'}
									<div class="flex gap-2">
										<input
											aria-label="Gold funded"
											type="number"
											min="0"
											class="input-bordered input input-sm w-full"
											placeholder="Funded gp"
											bind:value={drafts[card.id].funded_gp}
										/>
										<input
											aria-label="Gold goal"
											type="number"
											min="1"
											class="input-bordered input input-sm w-full"
											placeholder="Goal gp"
											bind:value={drafts[card.id].goal_gp}
										/>
									</div>
								{/if}
								{#if card.section === 'places'}
									<input
										aria-label="Map location"
										class="input-bordered input input-sm"
										maxlength="120"
										list="landing-location-names"
										placeholder="Map location to pin (optional)"
										bind:value={drafts[card.id].location_name}
									/>
								{/if}
							</div>
							<div class="flex flex-wrap items-center gap-2">
								<button
									type="button"
									class="btn btn-xs btn-primary"
									disabled={busy[card.id]}
									on:click={() => saveCard(card.id)}>Save</button
								>
								<input
									type="file"
									aria-label="Image file for {card.title}"
									accept="image/png,image/jpeg,image/webp"
									class="file-input-bordered file-input max-w-[200px] file-input-xs"
									on:change={(e) =>
										(files = { ...files, [card.id]: e.currentTarget.files?.[0] ?? null })}
								/>
								<button
									type="button"
									class="btn btn-xs btn-secondary"
									disabled={busy[card.id] || !files[card.id]}
									on:click={() => uploadImage(card.id)}>Upload</button
								>
								{#if card.has_image}
									<button
										type="button"
										class="btn btn-outline btn-xs"
										disabled={busy[card.id]}
										on:click={() => removeImage(card.id)}>Remove image</button
									>
								{/if}
								<button
									type="button"
									class="btn ml-auto btn-outline btn-xs btn-error"
									disabled={busy[card.id]}
									on:click={() => deleteCard(card.id)}>Delete card</button
								>
							</div>
							{#if errors[card.id]}
								<p role="alert" class="text-xs text-error">{errors[card.id]}</p>
							{/if}
						</div>
					</div>
				{/if}
			{/each}
		</div>
	{/each}

	<div class="space-y-2 border-t border-base-content/10 pt-4">
		<h3 class="text-sm font-semibold text-base-content">Add a card</h3>
		<div class="flex flex-wrap items-center gap-2">
			<select
				aria-label="New card section"
				class="select-bordered select select-sm"
				bind:value={newCard.section}
			>
				{#each SECTIONS as section (section.id)}
					<option value={section.id}>{section.label}</option>
				{/each}
			</select>
			<input
				aria-label="New card title"
				class="input-bordered input input-sm min-w-[200px] flex-1"
				maxlength="120"
				placeholder="Title (e.g. Bramwell, Highspire)"
				bind:value={newCard.title}
			/>
			{#if newCard.section === 'projects'}
				<input
					aria-label="New project gold goal"
					type="number"
					min="1"
					class="input-bordered input input-sm w-28"
					placeholder="Goal gp"
					bind:value={newCard.goal_gp}
				/>
			{/if}
			{#if newCard.section === 'places'}
				<input
					aria-label="New card map location"
					class="input-bordered input input-sm"
					maxlength="120"
					list="landing-location-names"
					placeholder="Map location (optional)"
					bind:value={newCard.location_name}
				/>
			{/if}
			<button
				type="button"
				class="btn btn-sm btn-secondary"
				disabled={creating}
				on:click={createCard}
			>
				{creating ? 'Adding…' : 'Add Card'}
			</button>
		</div>
		{#if createError}
			<p role="alert" class="text-xs text-error">{createError}</p>
		{/if}
	</div>
</fieldset>
