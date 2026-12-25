// The sentences of the app: one per phase of the star's life, the hint on the star, and the sheet "About the models".
window.SETEXT = {
  story: [
    "The young star shrinks under its weight and heats its centre until hydrogen can fuse.",
    "Hydrogen fuses to helium in the core, and the star burns steadily for billions of years.",
    "Hydrogen fuses in a shell around a growing helium core, and the star swells and cools.",
    "By the end of this phase the star will have swollen to 194 solar radii and lost about a fifth of its mass.",
    "Helium ignites off centre in a degenerate core, and the star shrinks to about 12 solar radii.",
    "Helium burns quietly in a convective core while hydrogen burns in a shell around it.",
    "Helium and hydrogen burn in shells around a carbon and oxygen core as the envelope is shed.",
    "The envelope is gone and the bare core heats from about 3,700 K to 83,000 K.",
    "The white dwarf shines from stored heat and ends with a radius of about 1.7 times the Earth's.",
  ],
  hint: ["Drag to turn the star.", "Point at the inside to read a depth.", "Tap the inside to read a depth."], // the last one on a screen without a pointer
  noModes: "This model has no oscillation modes to show in this run.",
  about: `<p>Stellar Explorer follows one star of one solar mass from birth to white dwarf. Between two of the 94 stored interiors only the surface and the numbers move.</p>
<h3>What is real</h3>
<ul>
<li>Colour on the surface and inside is the model's temperature, from dark red over orange to white, or from blue to white for a surface above about 15,000 K.</li>
<li>A fine line is a surface of equal pressure, half of the one below it. Hydrogen burning glows gold, helium burning pale blue.</li>
<li>The moving gas comes from a simple two-dimensional convection calculation, so only its pattern is physical.</li>
<li>The faint waves in the radiative zone follow the buoyancy frequency and are drawn far too strong. The glow around the star is artistic.</li>
<li>A chosen mode moves the star far larger and faster than in reality. Inside, orange is outward, blue inward and pale sideways, and the surface is brighter where it moves outward. I solved the oscillation equations at GYRE's frequencies for the displacement.</li>
<li>After the asymptotic giant phase nuclear reactions are off in this run, so the plot shows contraction energy.</li>
</ul>
<h3>Sources and thanks</h3>
<p>Thanks to R. Costa (IA Porto), who ran the models with MESA r24.08.1 (Paxton et al. 2011, ApJS 192, 3). Modes are from GYRE (Townsend and Teitler 2013, MNRAS 435, 3406). The data files are on <a href="https://github.com/AndreasWNeitzel/stellar-explorer-data">GitHub</a>.</p>
<p>Keys: left and right arrow for the model, square brackets for the mode, space to play.</p>`,
};
