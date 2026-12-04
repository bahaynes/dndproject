<script lang="ts">
	import { onDestroy } from 'svelte';
	import { api } from '$lib/api';
	import { auth } from '$lib/auth';
	import { API_BASE_URL } from '$lib/config';
	import CampaignLanding from '$lib/components/CampaignLanding.svelte';
	import LandingCardsEditor from '$lib/components/LandingCardsEditor.svelte';
	import LoadingSpinner from '$lib/components/LoadingSpinner.svelte';
	import PageHeader from '$lib/components/PageHeader.svelte';
	import type {
		LandingCardAdmin,
		LandingMapLayer,
		LandingPageAdminConfig,
		PublicLandingPage
	} from '$lib/types';

	const SLUG_RE = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
	const DISCORD_INVITE_RE = /^https:\/\/(?:discord\.gg|discord\.com\/invite)\/[A-Za-z0-9-]+\/?$/;
	const RESERVED_SLUGS = new Set([
		'login',
		'dashboard',
		'admin',
		'campaigns',
		'api',
		'docs',
		'privacy',
		'terms',
		'c',
		'new',
		'edit',
		'primary',
		'current',
		'by-slug',
		'sessions',
		'missions',
		'maps',
		'town',
		'characters',
		'roster',
		'store',
		'factions',
		'ledger'
	]);

	let loading = true;
	let saving = false;
	let uploadingHero = false;
	let removingHero = false;
	let showPreview = false;

	let loadError = '';
	let statusMsg = '';
	let saveError = '';
	let heroError = '';

	let savedConfig: LandingPageAdminConfig | null = null;
	let liveTeasers: Pick<
		PublicLandingPage,
		'upcoming_sessions' | 'factions' | 'world_stats' | 'map'
	> = {
		upcoming_sessions: [],
		factions: [],
		world_stats: null,
		map: null
	};

	// Form fields
	let slug = '';
	let isPublished = false;
	let isPrimary = false;
	let title = '';
	let tagline = '';
	let heroImageAlt = '';
	let bodyMarkdown = '';
	let discordInviteUrl = '';
	let showUpcomingSessions = true;
	let showFactions = true;
	let showWorldStats = true;
	let showHowItWorks = true;
	let featuredMapId = '';
	let featuredMapLayer: LandingMapLayer = 'topo';
	let cards: LandingCardAdmin[] = [];
	let cardImageUrls: Record<number, string> = {};

	// Validation state
	let slugError = '';
	let publishError = '';
	let inviteError = '';
	let slugTouched = false;

	let slugInputEl: HTMLInputElement | null = null;
	let publishCheckboxEl: HTMLInputElement | null = null;
	let inviteInputEl: HTMLInputElement | null = null;

	// Hero artwork state
	let fileInputEl: HTMLInputElement | null = null;
	let selectedFile: File | null = null;
	let heroPreviewUrl: string | null = null;

	function getToken(): string | null {
		return (
			$auth.token ??
			(typeof localStorage !== 'undefined' ? localStorage.getItem('accessToken') : null)
		);
	}

	function revokeHeroPreview() {
		if (heroPreviewUrl && typeof URL.revokeObjectURL === 'function') {
			URL.revokeObjectURL(heroPreviewUrl);
		}
		heroPreviewUrl = null;
	}

	onDestroy(() => {
		revokeHeroPreview();
		Object.values(cardImageUrls).forEach((u) => URL.revokeObjectURL?.(u));
	});

	// Wait for the layout to restore the session: on a hard refresh the auth store is still empty at mount.
	let configRequested = false;
	$: if ($auth.isAuthenticated && !configRequested) {
		configRequested = true;
		loadConfig();
	}

	async function loadConfig() {
		loading = true;
		loadError = '';
		try {
			const config: LandingPageAdminConfig = await api('GET', '/landing/current');
			applyConfig(config);
			if (config.has_hero_image) {
				await loadHeroPreview();
			} else {
				revokeHeroPreview();
			}
		} catch (e) {
			loadError = e instanceof Error ? e.message : 'Failed to load landing page settings.';
		} finally {
			loading = false;
		}
	}

	function applyConfig(config: LandingPageAdminConfig) {
		savedConfig = config;
		slug = config.slug ?? '';
		isPublished = config.is_published;
		isPrimary = config.is_primary;
		title = config.title ?? '';
		tagline = config.tagline ?? '';
		heroImageAlt = config.hero_image_alt ?? '';
		bodyMarkdown = config.body_markdown ?? '';
		discordInviteUrl = config.discord_invite_url ?? '';
		showUpcomingSessions = config.show_upcoming_sessions;
		showFactions = config.show_factions;
		showWorldStats = config.show_world_stats;
		showHowItWorks = config.show_how_it_works;
		featuredMapId = config.featured_map_id ? String(config.featured_map_id) : '';
		featuredMapLayer = config.featured_map_layer ?? 'topo';
		cards = config.cards ?? [];
	}

	// Card edits save on their own and must not reset unsaved fields in the main form.
	function applyCardUpdate(config: LandingPageAdminConfig) {
		savedConfig = config;
		cards = config.cards ?? [];
	}

	$: availableMaps = savedConfig?.available_maps ?? [];
	$: selectedMap = availableMaps.find((m) => String(m.id) === featuredMapId) ?? null;
	$: if (
		selectedMap &&
		!(featuredMapLayer === 'topo' ? selectedMap.has_topo : selectedMap.has_satellite)
	) {
		featuredMapLayer = selectedMap.has_topo ? 'topo' : 'satellite';
	}

	async function loadHeroPreview() {
		const token = getToken();
		if (!token || typeof URL.createObjectURL !== 'function') return;
		try {
			const res = await fetch(`${API_BASE_URL}/landing/current/hero-image`, {
				headers: { Authorization: `Bearer ${token}` }
			});
			if (!res.ok) return;
			const blob = await res.blob();
			revokeHeroPreview();
			heroPreviewUrl = URL.createObjectURL(blob);
		} catch {
			// Best-effort preview load
		}
	}

	function validateSlugValue(raw: string, publishing: boolean): string {
		const cleaned = raw.trim().toLowerCase();
		if (!cleaned) {
			return publishing ? 'A URL slug is required before publishing.' : '';
		}
		if (cleaned.length < 2 || cleaned.length > 64) {
			return 'Slug must be between 2 and 64 characters.';
		}
		if (!SLUG_RE.test(cleaned)) {
			return 'Slug may only contain lowercase letters, numbers, and single hyphens.';
		}
		if (RESERVED_SLUGS.has(cleaned)) {
			return `Slug "${cleaned}" is reserved.`;
		}
		return '';
	}

	function validateInviteValue(raw: string): string {
		const cleaned = raw.trim();
		if (!cleaned) return '';
		if (!DISCORD_INVITE_RE.test(cleaned)) {
			return 'Discord invite URL must start with https://discord.gg/ or https://discord.com/invite/.';
		}
		return '';
	}

	function handleAutoFillSlug() {
		const source = title.trim() || savedConfig?.campaign_name || 'campaign';
		const generated = source
			.toLowerCase()
			.replace(/[^a-z0-9]+/g, '-')
			.replace(/^-+|-+$/g, '')
			.slice(0, 64);
		slug = generated || 'campaign';
		slugError = validateSlugValue(slug, isPublished);
	}

	function handleFileChange(event: Event) {
		const input = event.target as HTMLInputElement;
		selectedFile = input.files?.[0] ?? null;
		heroError = '';
	}

	async function uploadHeroImage() {
		if (!selectedFile) {
			heroError = 'Select a PNG, JPEG, or WebP image file first.';
			return;
		}
		const token = getToken();
		if (!token) {
			heroError = 'You must be logged in to upload artwork.';
			return;
		}

		uploadingHero = true;
		heroError = '';
		statusMsg = '';
		try {
			const formData = new FormData();
			formData.append('file', selectedFile);

			const res = await fetch(`${API_BASE_URL}/landing/current/hero-image`, {
				method: 'POST',
				headers: { Authorization: `Bearer ${token}` },
				body: formData
			});

			if (!res.ok) {
				const err = await res.json().catch(() => ({}));
				throw new Error(err.detail ?? `Upload failed (${res.status}).`);
			}

			const updated: LandingPageAdminConfig = await res.json();
			savedConfig = updated;
			selectedFile = null;
			if (fileInputEl) fileInputEl.value = '';
			await loadHeroPreview();
			statusMsg = 'Hero banner uploaded.';
		} catch (e) {
			heroError = e instanceof Error ? e.message : 'Failed to upload hero banner.';
		} finally {
			uploadingHero = false;
		}
	}

	async function removeHeroImage() {
		removingHero = true;
		heroError = '';
		statusMsg = '';
		try {
			const updated: LandingPageAdminConfig = await api('DELETE', '/landing/current/hero-image');
			savedConfig = updated;
			revokeHeroPreview();
			selectedFile = null;
			if (fileInputEl) fileInputEl.value = '';
			statusMsg = 'Hero banner removed.';
		} catch (e) {
			heroError = e instanceof Error ? e.message : 'Failed to remove hero banner.';
		} finally {
			removingHero = false;
		}
	}

	async function togglePreview() {
		showPreview = !showPreview;
		if (showPreview && savedConfig?.is_published && savedConfig?.slug) {
			try {
				const res = await fetch(
					`${API_BASE_URL}/landing/by-slug/${encodeURIComponent(savedConfig.slug)}`
				);
				if (res.ok) {
					const pub: PublicLandingPage = await res.json();
					liveTeasers = {
						upcoming_sessions: pub.upcoming_sessions,
						factions: pub.factions,
						world_stats: pub.world_stats ?? null,
						map: pub.map ?? null
					};
				}
			} catch {
				// Preview still works with draft copy even if live teaser fetch fails
			}
		}
	}

	async function saveLanding() {
		statusMsg = '';
		saveError = '';
		slugTouched = true;

		slugError = validateSlugValue(slug, isPublished);
		publishError =
			isPrimary && !isPublished
				? 'Publish the landing page before setting it as the site homepage.'
				: '';
		inviteError = validateInviteValue(discordInviteUrl);

		if (slugError) {
			slugInputEl?.focus();
			return;
		}
		if (publishError) {
			publishCheckboxEl?.focus();
			return;
		}
		if (inviteError) {
			inviteInputEl?.focus();
			return;
		}

		saving = true;
		try {
			const cleanedSlug = slug.trim().toLowerCase() || null;
			const updated: LandingPageAdminConfig = await api('PUT', '/landing/current', {
				slug: cleanedSlug,
				is_published: isPublished,
				is_primary: isPrimary,
				title: title.trim() || null,
				tagline: tagline.trim() || null,
				hero_image_alt: heroImageAlt.trim() || null,
				body_markdown: bodyMarkdown.trim() || null,
				discord_invite_url: discordInviteUrl.trim() || null,
				show_upcoming_sessions: showUpcomingSessions,
				show_factions: showFactions,
				show_world_stats: showWorldStats,
				show_how_it_works: showHowItWorks,
				featured_map_id: selectedMap ? selectedMap.id : null,
				featured_map_layer: selectedMap ? featuredMapLayer : null
			});
			applyConfig(updated);
			statusMsg = updated.is_published
				? `Landing page saved and published at /c/${updated.slug}.`
				: 'Landing page draft saved.';
		} catch (e) {
			saveError = e instanceof Error ? e.message : 'Failed to save landing page.';
		} finally {
			saving = false;
		}
	}

	$: previewLanding = {
		slug: slug.trim().toLowerCase() || 'preview',
		campaign_name: savedConfig?.campaign_name ?? 'West Marches',
		title: title.trim() || savedConfig?.campaign_name || 'West Marches',
		tagline: tagline.trim() || null,
		hero_image_url: savedConfig?.public_hero_image_url ?? null,
		hero_image_alt: heroImageAlt.trim() || null,
		body_markdown: bodyMarkdown.trim() || null,
		discord_invite_url: discordInviteUrl.trim() || null,
		show_upcoming_sessions: showUpcomingSessions,
		show_factions: showFactions,
		show_world_stats: showWorldStats,
		show_how_it_works: showHowItWorks,
		upcoming_sessions: liveTeasers.upcoming_sessions,
		factions: liveTeasers.factions,
		world_stats: liveTeasers.world_stats,
		cards: cards.map((c) => ({
			id: c.id,
			section: c.section,
			title: c.title,
			subtitle: c.subtitle,
			body: c.body,
			image_url: null,
			image_alt: c.image_alt,
			goal_gp: c.goal_gp,
			funded_gp: c.funded_gp
		})),
		map: liveTeasers.map,
		updated_at: savedConfig?.updated_at ?? new Date().toISOString()
	} satisfies PublicLandingPage;
</script>

<svelte:head>
	<title>Landing Page | DM Console</title>
</svelte:head>

<PageHeader
	title="Landing Page"
	subtitle="Customize your campaign's public page, hero art, lore primer, and public teasers."
>
	<div slot="actions" class="flex flex-wrap items-center gap-2">
		<button
			type="button"
			class="btn btn-outline btn-sm"
			aria-pressed={showPreview}
			on:click={togglePreview}
		>
			{showPreview ? 'Back to Editor' : 'Preview'}
		</button>
		{#if savedConfig?.is_published && savedConfig?.slug}
			<a
				href="/c/{savedConfig.slug}"
				target="_blank"
				rel="noopener noreferrer"
				class="btn btn-primary btn-sm"
			>
				View Live Page
			</a>
		{/if}
	</div>
</PageHeader>

{#if loading}
	<LoadingSpinner size="lg" />
{:else if loadError}
	<div role="alert" class="alert text-sm alert-error">{loadError}</div>
{:else if showPreview}
	<div class="space-y-4">
		<div
			class="panel flex flex-wrap items-center justify-between gap-2 border-primary/30 bg-primary/5 px-4 py-3 text-xs"
		>
			<span>
				<strong>{isPublished ? 'Published Preview' : 'Draft Preview'}:</strong>
				Showing your current editor fields. Live upcoming tables, factions, and stats populate automatically
				when published.
			</span>
			<button type="button" class="btn btn-ghost btn-xs" on:click={() => (showPreview = false)}>
				Return to Editor
			</button>
		</div>
		<div class="overflow-hidden rounded-lg border border-base-content/15">
			<CampaignLanding
				landing={previewLanding}
				heroImageSrcOverride={heroPreviewUrl}
				imageSrcOverrides={cardImageUrls}
				previewMode={true}
			/>
		</div>
	</div>
{:else}
	<div class="space-y-6">
		{#if statusMsg}
			<div role="status" class="alert text-sm alert-success">{statusMsg}</div>
		{/if}
		{#if saveError}
			<div role="alert" class="alert text-sm alert-error">{saveError}</div>
		{/if}

		<form
			on:submit|preventDefault={saveLanding}
			aria-labelledby="landing-editor-heading"
			novalidate
			class="space-y-6"
		>
			<h2 id="landing-editor-heading" class="sr-only">Landing Page Configuration</h2>

			<!-- Publishing & URL -->
			<fieldset class="panel space-y-4 p-5" disabled={saving}>
				<legend class="section-label px-1">Publishing &amp; URL</legend>

				<div>
					<label for="landing-slug" class="mb-1 block text-xs font-medium text-base-content/80">
						Public URL Slug {#if isPublished}<span aria-hidden="true">*</span>{/if}
					</label>
					<div class="flex flex-wrap items-center gap-2">
						<span class="text-sm text-base-content/55">/c/</span>
						<input
							bind:this={slugInputEl}
							id="landing-slug"
							name="slug"
							type="text"
							maxlength="64"
							autocorrect="off"
							autocapitalize="none"
							spellcheck="false"
							placeholder="rattleguard"
							aria-describedby={slugError ? 'slug-help slug-error' : 'slug-help'}
							aria-invalid={slugError ? 'true' : undefined}
							bind:value={slug}
							on:input={() => {
								slugError = '';
							}}
							on:blur={() => {
								slugTouched = true;
								slugError = validateSlugValue(slug, isPublished);
							}}
							class="input-bordered input min-w-[220px] flex-1 input-sm"
						/>
						<button type="button" class="btn btn-outline btn-sm" on:click={handleAutoFillSlug}>
							Auto-fill
						</button>
					</div>
					<p id="slug-help" class="mt-1 text-xs text-base-content/60">
						Lowercase letters, numbers, and hyphens (2–64 characters). Required when published.
					</p>
					{#if slugError}
						<p id="slug-error" role="alert" class="mt-1 text-xs text-error">{slugError}</p>
					{/if}
				</div>

				<div class="space-y-2 pt-1">
					<div class="flex items-center gap-2.5">
						<input
							bind:this={publishCheckboxEl}
							id="landing-published"
							name="is_published"
							type="checkbox"
							class="checkbox checkbox-sm checkbox-primary"
							bind:checked={isPublished}
							on:change={() => {
								publishError = '';
								if (slugTouched || slug.trim()) {
									slugError = validateSlugValue(slug, isPublished);
								}
							}}
						/>
						<label for="landing-published" class="cursor-pointer text-sm text-base-content">
							Publish public landing page
						</label>
					</div>

					<div class="flex items-start gap-2.5">
						<input
							id="landing-primary"
							name="is_primary"
							type="checkbox"
							class="checkbox mt-0.5 checkbox-sm checkbox-primary"
							bind:checked={isPrimary}
							on:change={() => {
								publishError = '';
							}}
						/>
						<div>
							<label for="landing-primary" class="cursor-pointer text-sm text-base-content">
								Use as site homepage (<code>/</code>)
							</label>
							{#if savedConfig?.current_primary_campaign_name}
								<p class="text-xs text-warning">
									Currently assigned to <strong>{savedConfig.current_primary_campaign_name}</strong
									>. Saving with this checked replaces it.
								</p>
							{/if}
						</div>
					</div>
					{#if publishError}
						<p role="alert" class="text-xs text-error">{publishError}</p>
					{/if}
				</div>
			</fieldset>

			<!-- Hero & Community -->
			<fieldset class="panel space-y-4 p-5" disabled={saving}>
				<legend class="section-label px-1">Hero &amp; Community</legend>

				<div>
					<label for="landing-title" class="mb-1 block text-xs font-medium text-base-content/80">
						Headline
					</label>
					<input
						id="landing-title"
						name="title"
						type="text"
						maxlength="120"
						placeholder={savedConfig?.campaign_name ?? 'Campaign Name'}
						bind:value={title}
						class="input-bordered input w-full"
					/>
				</div>

				<div>
					<label for="landing-tagline" class="mb-1 block text-xs font-medium text-base-content/80">
						Tagline
					</label>
					<input
						id="landing-tagline"
						name="tagline"
						type="text"
						maxlength="280"
						placeholder="One-line pitch shown beneath the headline"
						bind:value={tagline}
						class="input-bordered input w-full"
					/>
				</div>

				<div>
					<label
						for="landing-discord-invite"
						class="mb-1 block text-xs font-medium text-base-content/80"
					>
						Discord Server Invite URL
					</label>
					<input
						bind:this={inviteInputEl}
						id="landing-discord-invite"
						name="discord_invite_url"
						type="url"
						maxlength="255"
						autocorrect="off"
						autocapitalize="none"
						spellcheck="false"
						placeholder="https://discord.gg/your-invite"
						aria-describedby={inviteError ? 'invite-help invite-error' : 'invite-help'}
						aria-invalid={inviteError ? 'true' : undefined}
						bind:value={discordInviteUrl}
						on:input={() => {
							inviteError = '';
						}}
						on:blur={() => {
							inviteError = validateInviteValue(discordInviteUrl);
						}}
						class="input-bordered input w-full"
					/>
					<p id="invite-help" class="mt-1 text-xs text-base-content/60">
						Optional public button for prospective players (<code>https://discord.gg/…</code> or
						<code>https://discord.com/invite/…</code>).
					</p>
					{#if inviteError}
						<p id="invite-error" role="alert" class="mt-1 text-xs text-error">{inviteError}</p>
					{/if}
				</div>

				<div class="space-y-3 border-t border-base-content/10 pt-4">
					<div>
						<label
							for="hero-file-input"
							class="mb-1 block text-xs font-medium text-base-content/80"
						>
							Hero Banner Artwork
						</label>
						<p id="hero-file-help" class="mb-2 text-xs text-base-content/60">
							PNG, JPEG, or WebP up to 5 MB. Automatically scaled to 1920×1080 max.
						</p>

						{#if heroPreviewUrl}
							<div
								class="mb-3 overflow-hidden rounded-md border border-base-content/15 bg-base-300"
							>
								<img
									src={heroPreviewUrl}
									alt={heroImageAlt || 'Current hero banner preview'}
									class="h-44 w-full object-cover"
								/>
							</div>
						{/if}

						<div class="flex flex-wrap items-center gap-2">
							<input
								bind:this={fileInputEl}
								id="hero-file-input"
								name="hero_file"
								type="file"
								accept="image/png,image/jpeg,image/webp"
								aria-describedby="hero-file-help"
								on:change={handleFileChange}
								class="file-input-bordered file-input max-w-xs file-input-sm"
							/>
							<button
								type="button"
								class="btn btn-secondary btn-sm"
								disabled={uploadingHero || !selectedFile}
								on:click={uploadHeroImage}
							>
								{uploadingHero ? 'Uploading...' : 'Upload Banner'}
							</button>
							{#if savedConfig?.has_hero_image || heroPreviewUrl}
								<button
									type="button"
									class="btn btn-outline btn-error btn-sm"
									disabled={removingHero}
									on:click={removeHeroImage}
								>
									{removingHero ? 'Removing...' : 'Remove Banner'}
								</button>
							{/if}
						</div>

						{#if heroError}
							<p role="alert" class="mt-2 text-xs text-error">{heroError}</p>
						{/if}
					</div>

					<div>
						<label
							for="landing-hero-alt"
							class="mb-1 block text-xs font-medium text-base-content/80"
						>
							Hero Image Alt Text
						</label>
						<input
							id="landing-hero-alt"
							name="hero_image_alt"
							type="text"
							maxlength="200"
							placeholder="Leave blank if decorative"
							bind:value={heroImageAlt}
							class="input-bordered input w-full input-sm"
						/>
					</div>
				</div>
			</fieldset>

			<!-- Campaign Primer (Markdown) -->
			<fieldset class="panel space-y-3 p-5" disabled={saving}>
				<legend class="section-label px-1">Campaign Primer (Markdown)</legend>
				<div>
					<label for="landing-body" class="mb-1 block text-xs font-medium text-base-content/80">
						Lore, Setting &amp; Table Rules
					</label>
					<p id="body-help" class="mb-2 text-xs text-base-content/60">
						Supports Markdown headings, lists, bold text, and quotes. Sanitized automatically before
						rendering.
					</p>
					<textarea
						id="landing-body"
						name="body_markdown"
						rows="12"
						maxlength="50000"
						aria-describedby="body-help"
						placeholder="Welcome to Rattleguard..."
						bind:value={bodyMarkdown}
						class="textarea-bordered textarea w-full font-mono text-sm"
					></textarea>
				</div>
			</fieldset>

			<!-- Public Sections -->
			<fieldset class="panel space-y-3 p-5" disabled={saving}>
				<legend class="section-label px-1">Public Sections</legend>
				<p class="text-xs text-base-content/60">
					Choose which live campaign summaries appear on your public page. Private DM notes, player
					identities, and faction scores are never exposed.
				</p>

				<div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
					<div class="flex items-center gap-2.5">
						<input
							id="toggle-sessions"
							name="show_upcoming_sessions"
							type="checkbox"
							class="checkbox checkbox-sm checkbox-primary"
							bind:checked={showUpcomingSessions}
						/>
						<label for="toggle-sessions" class="cursor-pointer text-sm text-base-content">
							Upcoming open session tables
						</label>
					</div>

					<div class="flex items-center gap-2.5">
						<input
							id="toggle-stats"
							name="show_world_stats"
							type="checkbox"
							class="checkbox checkbox-sm checkbox-primary"
							bind:checked={showWorldStats}
						/>
						<label for="toggle-stats" class="cursor-pointer text-sm text-base-content">
							World snapshot stats
						</label>
					</div>

					<div class="flex items-center gap-2.5">
						<input
							id="toggle-factions"
							name="show_factions"
							type="checkbox"
							class="checkbox checkbox-sm checkbox-primary"
							bind:checked={showFactions}
						/>
						<label for="toggle-factions" class="cursor-pointer text-sm text-base-content">
							Campaign factions overview
						</label>
					</div>

					<div class="flex items-center gap-2.5">
						<input
							id="toggle-how"
							name="show_how_it_works"
							type="checkbox"
							class="checkbox checkbox-sm checkbox-primary"
							bind:checked={showHowItWorks}
						/>
						<label for="toggle-how" class="cursor-pointer text-sm text-base-content">
							"Getting started" walkthrough
						</label>
					</div>
				</div>

				<div class="space-y-2 border-t border-base-content/10 pt-3">
					<label for="featured-map" class="block text-xs font-medium text-base-content/80">
						Featured map
					</label>
					<p class="text-xs text-base-content/60">
						Shows a baked topo or satellite layer with your Places crests pinned on it. Only places
						you add as cards are pinned.
					</p>
					<div class="flex flex-wrap items-center gap-3">
						<select
							id="featured-map"
							class="select-bordered select select-sm"
							bind:value={featuredMapId}
						>
							<option value="">No map</option>
							{#each availableMaps as m (m.id)}
								<option value={String(m.id)} disabled={!m.has_topo && !m.has_satellite}>
									{m.name}{!m.has_topo && !m.has_satellite ? ' (no baked layer)' : ''}
								</option>
							{/each}
						</select>
						{#if selectedMap}
							<label class="flex items-center gap-1.5 text-sm">
								<input
									type="radio"
									class="radio radio-sm"
									value="topo"
									disabled={!selectedMap.has_topo}
									bind:group={featuredMapLayer}
								/> Topographic
							</label>
							<label class="flex items-center gap-1.5 text-sm">
								<input
									type="radio"
									class="radio radio-sm"
									value="satellite"
									disabled={!selectedMap.has_satellite}
									bind:group={featuredMapLayer}
								/> Satellite
							</label>
						{/if}
					</div>
				</div>
			</fieldset>

			<div class="flex items-center justify-end gap-3">
				<button type="submit" class="btn btn-primary" disabled={saving}>
					{saving ? 'Saving...' : 'Save Landing Page'}
				</button>
			</div>
		</form>

		<LandingCardsEditor
			{cards}
			{getToken}
			locationNames={selectedMap?.location_names ?? []}
			bind:imageUrls={cardImageUrls}
			on:updated={(e) => applyCardUpdate(e.detail)}
		/>
	</div>
{/if}
