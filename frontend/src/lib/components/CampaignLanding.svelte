<script lang="ts">
	import { API_BASE_URL } from '$lib/config';
	import { safeExternalUrl } from '$lib/utils/url';
	import MarkdownRenderer from '$lib/components/MarkdownRenderer.svelte';
	import LandingMap from '$lib/components/LandingMap.svelte';
	import GettingStarted from '$lib/components/GettingStarted.svelte';
	import type { PublicLandingCard, PublicLandingPage } from '$lib/types';

	export let landing: PublicLandingPage;
	export let heroImageSrcOverride: string | null = null;
	export let isAuthenticated = false;
	export let hasCampaign = false;
	export let previewMode = false;
	/** Card id -> local image URL, for the DM preview of unpublished art. */
	export let imageSrcOverrides: Record<number, string> = {};

	const HEX_COLOR_RE = /^#[0-9a-fA-F]{3,8}$/;

	function resolveApiUrl(url: string | null | undefined, cardId?: number): string | null {
		if (cardId !== undefined && imageSrcOverrides[cardId]) return imageSrcOverrides[cardId];
		if (!url) return null;
		if (url.startsWith('/api/')) {
			return `${API_BASE_URL.replace(/\/$/, '')}${url.slice(4)}`;
		}
		return url;
	}

	$: resolvedHeroUrl = heroImageSrcOverride ?? resolveApiUrl(landing.hero_image_url);
	$: cards = landing.cards ?? [];
	$: people = cards.filter((c) => c.section === 'people');
	$: places = cards.filter((c) => c.section === 'places');
	$: gallery = cards.filter((c) => c.section === 'gallery');
	$: projects = cards.filter((c) => c.section === 'projects' && c.goal_gp);
	$: funding = projects.filter((p) => (p.funded_gp ?? 0) < (p.goal_gp ?? 0));
	$: built = projects.filter((p) => (p.funded_gp ?? 0) >= (p.goal_gp ?? 0));

	function cardImage(card: PublicLandingCard): string | null {
		return resolveApiUrl(card.image_url, card.id);
	}
	$: safeInviteUrl = safeExternalUrl(landing.discord_invite_url);

	function safeFactionColor(color: string | null | undefined): string | null {
		if (!color) return null;
		const trimmed = color.trim();
		return HEX_COLOR_RE.test(trimmed) ? trimmed : null;
	}

	function formatSessionDate(iso: string): string {
		const date = new Date(iso);
		if (Number.isNaN(date.getTime())) return iso;
		return date.toLocaleDateString(undefined, {
			weekday: 'short',
			month: 'short',
			day: 'numeric',
			hour: 'numeric',
			minute: '2-digit'
		});
	}
</script>

<svelte:head>
	{#if !previewMode}
		<title>{landing.title} | West Marches</title>
	{/if}
</svelte:head>

<div class="bg-base-100">
	<!-- Hero Section -->
	<section class="relative overflow-hidden border-b border-base-content/10 bg-base-200">
		{#if resolvedHeroUrl}
			<img
				src={resolvedHeroUrl}
				alt={landing.hero_image_alt ?? ''}
				fetchpriority="high"
				decoding="async"
				class="absolute inset-0 h-full w-full object-cover"
			/>
			<div
				class="absolute inset-0 bg-gradient-to-b from-base-100/10 via-base-100/45 to-base-100"
				aria-hidden="true"
			></div>
		{:else}
			<div
				class="absolute inset-0 bg-[radial-gradient(ellipse_at_top,_rgba(212,168,83,0.14),_transparent_65%)]"
				aria-hidden="true"
			></div>
		{/if}

		<div
			class="relative z-10 mx-auto max-w-5xl px-6 py-20 text-center sm:py-28 {resolvedHeroUrl
				? 'min-h-[70vh] [text-shadow:0_2px_12px_rgba(0,0,0,0.85)] sm:pt-40'
				: ''}"
		>
			{#if landing.campaign_name && landing.title !== landing.campaign_name}
				<p class="section-label mb-3 text-primary">{landing.campaign_name}</p>
			{/if}

			<h1
				class="text-4xl leading-tight font-[var(--font-cinzel)] font-bold text-primary sm:text-6xl md:text-7xl"
			>
				{landing.title}
			</h1>

			{#if landing.tagline}
				<p class="mx-auto mt-5 max-w-2xl text-base leading-relaxed text-base-content/85 sm:text-xl">
					{landing.tagline}
				</p>
			{/if}

			<div class="mt-9 flex flex-wrap items-center justify-center gap-3">
				{#if isAuthenticated && hasCampaign}
					<a href="/dashboard" class="btn btn-lg btn-primary">Go to Dashboard</a>
				{:else}
					<a
						href="{API_BASE_URL}/auth/discord/login"
						data-sveltekit-reload
						class="btn gap-3 px-8 font-bold text-white shadow-xl btn-lg"
						style="background-color: #5865F2; border-color: #5865F2;"
					>
						<svg
							aria-hidden="true"
							class="h-5 w-5"
							fill="currentColor"
							viewBox="0 0 127.14 96.36"
							xmlns="http://www.w3.org/2000/svg"
						>
							<path
								d="M107.7,8.07A105.15,105.15,0,0,0,81.47,0a72.06,72.06,0,0,0-3.36,6.83A97.68,97.68,0,0,0,49,6.83,72.37,72.37,0,0,0,45.64,0,105.89,105.89,0,0,0,19.39,8.09C2.79,32.65-1.71,56.6.54,80.21h0A105.73,105.73,0,0,0,32.71,96.36,77.7,77.7,0,0,0,39.6,85.25a68.42,68.42,0,0,1-10.85-5.18c.91-.66,1.8-1.34,2.66-2a75.57,75.57,0,0,0,64.32,0c.87.71,1.76,1.39,2.66,2a68.68,68.68,0,0,1-10.87,5.19,77,77,0,0,0,6.89,11.1A105.25,105.25,0,0,0,126.6,80.22h0C129.24,52.84,122.09,29.11,107.7,8.07ZM42.45,65.69C36.18,65.69,31,60,31,53s5-12.74,11.43-12.74S54,46,53.89,53,48.84,65.69,42.45,65.69Zm42.24,0C78.41,65.69,73.25,60,73.25,53s5-12.74,11.44-12.74S96.23,46,96.12,53,91.08,65.69,84.69,65.69Z"
							/>
						</svg>
						Login with Discord
					</a>
				{/if}

				{#if safeInviteUrl}
					<a
						href={safeInviteUrl}
						target="_blank"
						rel="noopener noreferrer"
						class="btn btn-outline btn-lg"
					>
						Join Discord Server
					</a>
				{/if}

				{#if landing.show_how_it_works}
					<a href="#getting-started-heading" class="btn btn-outline btn-lg">How to Start</a>
				{/if}
			</div>
		</div>
	</section>

	<div class="page-container space-y-12">
		<!-- Build board: town projects players fund with their gold -->
		{#if projects.length > 0}
			<section aria-labelledby="build-board-heading">
				<h2
					id="build-board-heading"
					class="mb-4 text-2xl font-[var(--font-cinzel)] font-semibold text-base-content"
				>
					{landing.title} is building
				</h2>
				{#if funding.length > 0}
					<div class="grid grid-cols-1 gap-4 md:grid-cols-2">
						{#each funding as project (project.id)}
							<article class="panel p-5">
								<div class="flex items-baseline justify-between gap-3">
									<h3 class="text-lg font-semibold text-base-content">{project.title}</h3>
									<p class="stat-num shrink-0 text-sm text-primary">
										{project.funded_gp ?? 0} / {project.goal_gp} gp
									</p>
								</div>
								<progress
									class="progress mt-2 w-full progress-primary"
									value={project.funded_gp ?? 0}
									max={project.goal_gp}
									aria-label="{project.title}: {project.funded_gp ?? 0} of {project.goal_gp} gold"
								></progress>
								{#if project.body}
									<p class="mt-2 text-sm leading-relaxed text-base-content/80">{project.body}</p>
								{/if}
								{#if project.subtitle}
									<p class="mt-2 text-xs text-base-content/60">{project.subtitle}</p>
								{/if}
							</article>
						{/each}
					</div>
				{/if}
				{#if built.length > 0}
					<p class="mt-4 text-sm text-base-content/70">
						<span class="font-semibold text-base-content">Built:</span>
						{#each built as project, i (project.id)}{i ? ' · ' : ''}{project.title}{project.subtitle
								? ` (${project.subtitle})`
								: ''}{/each}
					</p>
				{/if}
			</section>
		{/if}

		<!-- Places & Map -->
		{#if landing.map || places.length > 0}
			<section aria-labelledby="places-heading">
				<h2
					id="places-heading"
					class="mb-4 text-2xl font-[var(--font-cinzel)] font-semibold text-base-content"
				>
					The Lay of the Land
				</h2>
				{#if landing.map}
					<div class="mb-6">
						<LandingMap map={landing.map} resolveUrl={resolveApiUrl} />
					</div>
				{/if}
				{#if places.length > 0}
					<div class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
						{#each places as place (place.id)}
							{@const src = cardImage(place)}
							<article class="panel flex gap-4 p-4">
								{#if src}
									<img
										{src}
										alt={place.image_alt ?? ''}
										loading="lazy"
										class="h-20 w-20 shrink-0 object-contain"
									/>
								{/if}
								<div class="min-w-0">
									<h3 class="font-semibold text-base-content">{place.title}</h3>
									{#if place.subtitle}
										<p class="text-xs text-primary">{place.subtitle}</p>
									{/if}
									{#if place.body}
										<p class="mt-1 text-sm leading-relaxed text-base-content/75">{place.body}</p>
									{/if}
								</div>
							</article>
						{/each}
					</div>
				{/if}
			</section>
		{/if}

		<!-- Gallery: alternating image/text bands -->
		{#if gallery.length > 0}
			<section aria-labelledby="gallery-heading" class="space-y-8">
				<h2 id="gallery-heading" class="sr-only">The World</h2>
				{#each gallery as shot, i (shot.id)}
					{@const src = cardImage(shot)}
					<article class="grid grid-cols-1 items-center gap-6 md:grid-cols-2">
						{#if src}
							<img
								{src}
								alt={shot.image_alt ?? ''}
								loading="lazy"
								class="aspect-video w-full rounded-lg border border-base-content/10 object-cover {i %
								2
									? 'md:order-2'
									: ''}"
							/>
						{/if}
						<div class={src ? '' : 'md:col-span-2'}>
							<h3 class="text-2xl font-[var(--font-cinzel)] font-semibold text-base-content">
								{shot.title}
							</h3>
							{#if shot.subtitle}
								<p class="mt-1 text-sm text-primary">{shot.subtitle}</p>
							{/if}
							{#if shot.body}
								<p class="mt-3 leading-relaxed text-base-content/80">{shot.body}</p>
							{/if}
						</div>
					</article>
				{/each}
			</section>
		{/if}

		<!-- Campaign Primer / Lore -->
		{#if landing.body_markdown?.trim()}
			<section aria-labelledby="campaign-primer-heading">
				<h2
					id="campaign-primer-heading"
					class="mb-4 text-2xl font-[var(--font-cinzel)] font-semibold text-base-content"
				>
					About the Campaign
				</h2>
				<div class="panel p-6 sm:p-8">
					<MarkdownRenderer content={landing.body_markdown} />
				</div>
			</section>
		{/if}

		<!-- Getting started -->
		{#if landing.show_how_it_works}
			<GettingStarted discordInviteUrl={landing.discord_invite_url} />
		{/if}

		<!-- Upcoming Open Tables -->
		{#if landing.show_upcoming_sessions && landing.upcoming_sessions.length > 0}
			<section aria-labelledby="upcoming-tables-heading">
				<div class="mb-4 flex items-baseline justify-between gap-4">
					<h2
						id="upcoming-tables-heading"
						class="text-2xl font-[var(--font-cinzel)] font-semibold text-base-content"
					>
						Upcoming Tables
					</h2>
					<span class="text-xs text-base-content/60">Sign in to claim a seat</span>
				</div>

				<div class="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
					{#each landing.upcoming_sessions as session (session.id)}
						<article class="panel flex flex-col gap-3 p-5">
							<header class="flex items-start justify-between gap-2">
								<h3 class="text-base font-semibold text-base-content">{session.name}</h3>
								<span class="badge badge-outline badge-sm">{session.status}</span>
							</header>

							<div class="space-y-1.5 text-sm text-base-content/75">
								<p>
									<time datetime={session.session_date}
										>{formatSessionDate(session.session_date)}</time
									>
								</p>
								{#if session.confirmed_mission_name}
									<p class="text-base-content/90">
										Quest: <span class="font-medium text-primary"
											>{session.confirmed_mission_name}</span
										>
									</p>
								{/if}
							</div>

							<footer
								class="mt-auto flex items-center justify-between border-t border-base-content/10 pt-3 text-xs"
							>
								<span
									class={session.open_seats > 0
										? 'font-medium text-success'
										: 'text-base-content/60'}
								>
									{session.open_seats > 0
										? `${session.open_seats} of ${session.max_players} seats open`
										: 'Table full'}
								</span>
								<span class="stat-num text-base-content/60">
									{session.seats_taken}/{session.max_players} seated
								</span>
							</footer>
						</article>
					{/each}
				</div>
			</section>
		{/if}

		<!-- People -->
		{#if people.length > 0}
			<section aria-labelledby="people-heading">
				<h2
					id="people-heading"
					class="mb-4 text-2xl font-[var(--font-cinzel)] font-semibold text-base-content"
				>
					Faces in Town
				</h2>
				<div class="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
					{#each people as person (person.id)}
						{@const src = cardImage(person)}
						<article class="panel overflow-hidden">
							{#if src}
								<img
									{src}
									alt={person.image_alt ?? person.title}
									loading="lazy"
									class="aspect-[4/5] w-full object-cover object-top"
								/>
							{/if}
							<div class="p-4">
								<h3 class="font-semibold text-base-content">{person.title}</h3>
								{#if person.subtitle}
									<p class="text-xs text-primary">{person.subtitle}</p>
								{/if}
								{#if person.body}
									<p class="mt-2 text-sm leading-relaxed text-base-content/75">{person.body}</p>
								{/if}
							</div>
						</article>
					{/each}
				</div>
			</section>
		{/if}

		<!-- Factions -->
		{#if landing.show_factions && landing.factions.length > 0}
			<section aria-labelledby="factions-heading">
				<h2
					id="factions-heading"
					class="mb-4 text-2xl font-[var(--font-cinzel)] font-semibold text-base-content"
				>
					Factions
				</h2>
				<div class="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
					{#each landing.factions as faction (faction.faction_name)}
						{@const accentColor = safeFactionColor(faction.color)}
						<article
							class="panel flex flex-col gap-2 p-5"
							style={accentColor ? `border-left: 3px solid ${accentColor}` : undefined}
						>
							<h3 class="text-base font-semibold text-base-content">{faction.faction_name}</h3>
							{#if faction.description}
								<p class="text-sm leading-relaxed text-base-content/75">{faction.description}</p>
							{/if}
						</article>
					{/each}
				</div>
			</section>
		{/if}

		<!-- World Stats Strip -->
		{#if landing.show_world_stats && landing.world_stats}
			<section aria-labelledby="world-stats-heading">
				<h2 id="world-stats-heading" class="sr-only">Campaign Snapshot</h2>
				<dl class="grid grid-cols-2 gap-4 sm:grid-cols-4">
					<div class="panel p-4 text-center">
						<dt class="section-label">Active Adventurers</dt>
						<dd class="stat-num mt-1 text-2xl font-bold text-primary">
							{landing.world_stats.active_characters}
						</dd>
					</div>
					<div class="panel p-4 text-center">
						<dt class="section-label">Hexes Explored</dt>
						<dd class="stat-num mt-1 text-2xl font-bold text-primary">
							{landing.world_stats.discovered_hexes}
						</dd>
					</div>
					<div class="panel p-4 text-center">
						<dt class="section-label">Expeditions Run</dt>
						<dd class="stat-num mt-1 text-2xl font-bold text-primary">
							{landing.world_stats.completed_sessions}
						</dd>
					</div>
					<div class="panel p-4 text-center">
						<dt class="section-label">Upcoming Tables</dt>
						<dd class="stat-num mt-1 text-2xl font-bold text-primary">
							{landing.world_stats.upcoming_sessions}
						</dd>
					</div>
				</dl>
			</section>
		{/if}
	</div>
</div>
