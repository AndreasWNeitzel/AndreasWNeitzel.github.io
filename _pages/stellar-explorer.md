---
layout: page
permalink: /stellar-explorer/
title: Stellar Explorer
nav_section: Software
crumb: {label: Software, url: /software/}
description: One solar-mass star from birth to white dwarf, cut open, with its interior, oscillation modes and history plotted beside it.
lede: Follow one star of one solar mass from birth to white dwarf, cut open, and turn it, play its oscillation modes and read its interior at any depth.
---
<div class="se-top">
  <div class="prose stack-m">
    <p>R. Costa ran the models with the stellar evolution code MESA and computed the oscillation frequencies with the code GYRE. I built the explorer.</p>
    <p class="no-print"><a class="btn btn--primary" href="{{ '/stellar-explorer/app.html' | relative_url }}">Open Stellar Explorer</a></p>
    <h2 id="data">Data and scope</h2>
    <p>The run follows one star of one solar mass and solar metallicity through 13,024 steps (MESA r24.08.1, Paxton et al. 2011, ApJS 192, 3; GYRE, Townsend and Teitler 2013, MNRAS 435, 3406). It saved the complete interior of 94 of them. Of these, 85 have at least one oscillation mode that the explorer can show. It shows a mode only when the run resolved it and its frequency lies below the acoustic cut-off, above which the star no longer traps the waves. I solved the oscillation equations at GYRE's frequencies to obtain the movement of the gas. The data files are <a href="https://github.com/AndreasWNeitzel/stellar-explorer-data">on GitHub</a>.</p>
  </div>
  <div class="se-side"><figure class="se-fig" data-credit="own">{% include figures/art-hr.svg %}<figcaption class="credit">The track the app follows; points with a stored interior are coloured by phase.</figcaption></figure><img class="se-pic" src="{{ '/assets/img/heroes/card_explorer.webp' | relative_url }}" width="1600" height="900" alt="" role="presentation" loading="lazy" decoding="async"></div>
</div>
