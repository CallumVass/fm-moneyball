# The approved design is the spec

The person approved these screens, so the product must look like them, not only do what they describe. This folder
holds:

- `brief.md`: who uses the product and where, how it is organised, how the key tasks work, the direction, and the
  stack.
- `screens.json`: the key screens, with their routes and what each is for.
- `screens/<id>.html` and `screens/<id>-{1440,1024,390}.png`: one mockup per screen, with its screenshots.
- `screens/assets/`: the images the mockups use. Bring them into the app.
- `approved.json`: which screens the person approved, with their notes.

`DESIGN.md` at the project root holds the tokens and the look's grammar.

## Building it

1. **Shared look first.** Before any screen, set the app's theme to the tokens in `DESIGN.md` and the mockups: fonts,
   palette, type scale, radius, spacing, and the page shell with its header, navigation and logo. Don't keep the
   starter's look.
2. **Then each screen from its mockup:** the same layout, components, copy, imagery and states. Use the project's
   component library, styled to match. Follow the `build-design` skill. Map every value to a token, build only what
   the mockup shows, and leave everything around the screen as it was.
3. **Compare before calling it done.** Shoot the built screen at 1440, 1024 and 390 wide and put each shot beside the
   mockup's. Walk it element by element and fix every difference you caused. A simplified version of a screen is not
   done. Close with `build-design`'s table: element, design, built, status.
4. **A departure is the person's call.** If the mockup can't be built as drawn, ask before changing it. Then update
   the mockup and its approval on the next design run.

## Proving it

The build holds itself to this, screen by screen and journey by journey: nothing reviews it afterwards. Each
approved screen exists at its route, does what its purpose says, works at the three sizes, and looks like its
mockup: the build shoots it beside the mockup and is refused a screen more than 5% of its pixels away unless it
names the difference. A screen that works but plainly departs from its mockup isn't built: a missing section,
control or state, another layout, a simplified version, or copy that says something else. Then each journey is
driven in the running app, as its user, before it counts as done. The person sees the running app next.
