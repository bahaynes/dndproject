<script lang="ts">
	import type { PublicLandingMap } from '$lib/types';

	export let map: PublicLandingMap;
	/** Turns a backend `/api/...` path into a fetchable URL. */
	export let resolveUrl: (url: string | null | undefined, cardId?: number) => string | null;

	$: b = map.bounds;
	$: width = b.max_x - b.min_x;
	$: height = b.max_y - b.min_y;
	// Crest size in map units: a bit wider than one hex, never vanishingly small on huge maps.
	$: pinSize = Math.max(map.hex_size * 1.6, width / 16);
	// Put a label above its crest when another pin sits just below, so neighbouring towns don't collide.
	$: labelAbove = new Set(
		map.pins
			.filter((p) =>
				map.pins.some(
					(o) => o !== p && o.y > p.y && o.y - p.y < pinSize * 1.4 && Math.abs(o.x - p.x) < pinSize
				)
			)
			.map((p) => p.card_id)
	);
</script>

<figure class="overflow-hidden rounded-lg border border-base-content/15 bg-base-300">
	<svg
		viewBox="{b.min_x} {b.min_y} {width} {height}"
		class="mx-auto block h-auto max-h-[75vh] w-full"
		role="img"
		aria-label="{map.name} map{map.pins.length
			? `: ${map.pins.map((p) => p.title).join(', ')}`
			: ''}"
	>
		<image
			href={resolveUrl(map.image_url)}
			x={b.min_x}
			y={b.min_y}
			{width}
			{height}
			preserveAspectRatio="none"
		/>
		{#each map.pins as pin (pin.card_id)}
			{@const src = resolveUrl(pin.image_url, pin.card_id)}
			<g transform="translate({pin.x} {pin.y})">
				<title>{pin.title}</title>
				{#if src}
					<image
						href={src}
						x={-pinSize / 2}
						y={-pinSize * 0.62}
						width={pinSize}
						height={pinSize}
						style="filter: drop-shadow(0 0 {pinSize * 0.05}px rgba(0,0,0,0.85))"
					/>
				{:else}
					<circle r={pinSize * 0.18} fill="currentColor" class="text-primary" stroke="black" />
				{/if}
				<text
					y={labelAbove.has(pin.card_id) ? -pinSize * 0.7 : pinSize * 0.58}
					text-anchor="middle"
					font-size={pinSize * 0.26}
					font-weight="700"
					fill="white"
					stroke="black"
					stroke-width={pinSize * 0.05}
					paint-order="stroke"
				>
					{pin.title}
				</text>
			</g>
		{/each}
	</svg>
	<figcaption class="px-4 py-2 text-xs text-base-content/60">{map.name}</figcaption>
</figure>
