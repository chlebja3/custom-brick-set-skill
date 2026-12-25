// The six tabs, in order: the phases' order (figures 2, scene 3, box 6, tutorial 7, print 8), then Choices
// (any phase). `later` is what the empty state says under the hint until the tab has content.
export const TABS = [
  {
    id: 'figures',
    label: 'Figures',
    later: 'When Claude has looked at your photos, every person and pet gets a shortlist of hair, faces, torsos and legs here. You can try any combination on a 3D figure and star the ones you like.',
  },
  {
    id: 'scene',
    label: 'Scene',
    later: 'Once you have chosen the figures and Claude has built the first version of the model, you can turn it around here in 3D, click a brick to point at it, and put two versions side by side. If you give Claude a photo of the place, it shows here next to the model.',
  },
  {
    id: 'box',
    label: 'Box',
    later: 'When the box art is ready, you can turn the finished box around here in 3D and fold it open and closed, before anything is printed.',
  },
  {
    id: 'tutorial',
    label: 'Tutorial',
    later: "When the model is finished, Claude lays out the booklet here. You'll flip through it page by page and see every step in 3D, to check it can really be built.",
  },
  {
    id: 'print',
    label: 'Print',
    later: 'Before anything goes to the print shop, you can check every file here: the flat box sheet with its cut and fold lines, the booklet sheets, and the numbers the shop will ask for.',
  },
  {
    id: 'choices',
    label: 'Choices',
    later: 'Whenever Claude needs your decision (colours, figure parts, box sides, fonts, print options), it shows the options here side by side, with pictures or in 3D. Click the one you want and Claude reads it.',
  },
];

export const TAB_IDS = TABS.map((tab) => tab.id);

