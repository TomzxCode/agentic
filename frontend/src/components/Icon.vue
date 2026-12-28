<script>
import { h } from 'vue'

// The glyphs the command palette shows in front of an item (and the sidebar
// nav, which shares the page glyphs). Each entry is the inner markup of a 24x24
// stroke icon, rendered with a render function so no v-html lands in templates.
const ICONS = {
  // Pages: the sidebar's bottom nav. Each page keeps one silhouette that the
  // others do not use, so they stay apart at nav size: Tasks a checklist, Inbox
  // a mail tray, Reviews a document, My PRs a pull-request glyph, Feedback a
  // speech bubble, Decisions a signpost, Stack layers, Gantt and Metrics a chart
  // (bars against a trend line), Items a box, Graph a node network, Events a
  // stream, People a pair, Repositories a book, Scheduled tasks a clock, Time a
  // pie timer, Settings a gear.
  tasks: [
    ['path', { d: 'M10 5.5h9.5M10 12h9.5M10 18.5h9.5' }],
    ['path', { d: 'M3.5 5.2l1.6 1.6 3-3.2' }],
    ['path', { d: 'M3.5 11.7l1.6 1.6 3-3.2' }],
    ['path', { d: 'M3.5 18.2l1.6 1.6 3-3.2' }]
  ],
  inbox: [
    ['polyline', { points: '21 12 15.6 12 13.8 14.7 10.2 14.7 8.4 12 3 12' }],
    [
      'path',
      {
        d: 'M6.1 5.8 3 12v5.4a1.8 1.8 0 0 0 1.8 1.8h14.4a1.8 1.8 0 0 0 1.8-1.8v-5.4l-3.11-6.2A1.8 1.8 0 0 0 16.28 4.8H7.72a1.8 1.8 0 0 0-1.61 1z'
      }
    ]
  ],
  reviews: [
    ['path', { d: 'M13.5 3H7.5a2.5 2.5 0 0 0-2.5 2.5v13A2.5 2.5 0 0 0 7.5 21h9a2.5 2.5 0 0 0 2.5-2.5V8.5z' }],
    ['path', { d: 'M13.5 3v4a1.5 1.5 0 0 0 1.5 1.5h4' }],
    ['path', { d: 'M9.5 14.6l1.9 1.9 3.6-3.8' }]
  ],
  // Review scores: a gauge with a needle, the 0-1 reading the charts track.
  scores: [
    ['path', { d: 'M4 17a8 8 0 0 1 16 0' }],
    ['path', { d: 'M12 17 16.6 11.4' }],
    ['circle', { cx: 12, cy: 17, r: 1.4 }],
    ['path', { d: 'M4.6 13.5v1.2M8 10.2v1.2M12 9v1.2M16 10.2v1.2M19.4 13.5v1.2' }]
  ],
  pulls: [
    ['circle', { cx: 6, cy: 6, r: 2.5 }],
    ['circle', { cx: 6, cy: 18, r: 2.5 }],
    ['path', { d: 'M6 8.5v7' }],
    ['path', { d: 'M13.5 6H16a3.5 3.5 0 0 1 3.5 3.5V13' }],
    ['path', { d: 'M16.2 10.6 19.5 13.9l3.3-3.3' }]
  ],
  feedback: [
    [
      'path',
      {
        d: 'M20.8 11.5c0 3.7-3.9 6.7-8.8 6.7-1 0-2-.1-2.9-.4L4 20.4l1.3-3.1A6.3 6.3 0 0 1 3.2 11.5c0-3.7 3.9-6.7 8.8-6.7s8.8 3 8.8 6.7z'
      }
    ],
    ['path', { d: 'M9.2 11.6l2 2 3.8-4' }]
  ],
  decisions: [
    ['path', { d: 'M12 3v18' }],
    ['path', { d: 'M12 7h6.6l2.4 2.7-2.4 2.7H12' }],
    ['path', { d: 'M12 14.2H5.4L3 16.9l2.4 2.7H12' }]
  ],
  stack: [
    ['path', { d: 'M12 3.4 20.5 7.9 12 12.4 3.5 7.9z' }],
    ['path', { d: 'M3.5 12l8.5 4.5 8.5-4.5' }],
    ['path', { d: 'M3.5 16.1l8.5 4.5 8.5-4.5' }]
  ],
  gantt: [
    ['path', { d: 'M10 6.5h7.5' }],
    ['path', { d: 'M7 11.5h7' }],
    ['path', { d: 'M12 16.5h5.5' }],
    ['path', { d: 'M3.5 3.5v14.5a2.5 2.5 0 0 0 2.5 2.5h14.5' }]
  ],
  graph: [
    ['circle', { cx: 6, cy: 6, r: 2.4 }],
    ['circle', { cx: 6, cy: 18, r: 2.4 }],
    ['circle', { cx: 18, cy: 12, r: 2.4 }],
    ['path', { d: 'M8.2 7.2 15.8 11M8.2 16.8 15.8 13' }]
  ],
  events: [
    ['path', { d: 'M6 4.5v15' }],
    ['circle', { cx: 6, cy: 6, r: 1.4 }],
    ['circle', { cx: 6, cy: 12, r: 1.4 }],
    ['circle', { cx: 6, cy: 18, r: 1.4 }],
    ['path', { d: 'M10.5 6h9M10.5 12h9M10.5 18h6' }]
  ],
  metrics: [
    ['path', { d: 'M3.5 3.5v14.5a2.5 2.5 0 0 0 2.5 2.5h14.5' }],
    ['path', { d: 'M7 15.5l3.5-3.8 3 2.6 5.5-6' }]
  ],
  schedule: [
    ['circle', { cx: 12, cy: 12, r: 8.5 }],
    ['path', { d: 'M12 6.8V12l3.5 2.2' }]
  ],
  // Time: a pie timer, a clock face with a filled quarter, so the page stays
  // apart from Scheduled tasks' clock.
  time: [
    ['circle', { cx: 12, cy: 12, r: 8.3 }],
    ['path', { d: 'M12 12V3.7A8.3 8.3 0 0 1 20.3 12z', fill: 'currentColor', stroke: 'none' }]
  ],
  // Execution graphs: a flow of two boxes joined by an arrow, distinct from
  // the task Graph's node network.
  graphs: [
    ['rect', { x: 3, y: 3.5, width: 7.4, height: 5.6, rx: 1.2 }],
    ['rect', { x: 13.6, y: 14.9, width: 7.4, height: 5.6, rx: 1.2 }],
    ['path', { d: 'M10.4 6.3h5.2a2 2 0 0 1 2 2v6.6' }],
    ['path', { d: 'M15.2 12.5l2.4 2.6 2.4-2.6' }]
  ],
  // Process: three stations in a line with an arrow flowing through them.
  // On call: a bell, the alert that reaches the person on rotation.
  oncall: [
    ['path', { d: 'M18 8.5a6 6 0 0 0-12 0c0 6.5-2.5 6.5-2.5 8.5h17c0-2-2.5-2-2.5-8.5' }],
    ['path', { d: 'M10 20a2.3 2.3 0 0 0 4 0' }]
  ],
  process: [
    ['rect', { x: 2.5, y: 8.75, width: 5.2, height: 6.5, rx: 1.2 }],
    ['rect', { x: 9.4, y: 8.75, width: 5.2, height: 6.5, rx: 1.2 }],
    ['path', { d: 'M7.7 12h1.7' }],
    ['path', { d: 'M14.6 12h4.2' }],
    ['path', { d: 'M16.6 9.6 19.2 12l-2.6 2.4' }]
  ],
  slack: [
    [
      'path',
      {
        d: 'M5.042 15.165a2.528 2.528 0 0 1-2.52 2.523A2.528 2.528 0 0 1 0 15.165a2.527 2.527 0 0 1 2.522-2.52h2.52v2.52zM6.313 15.165a2.527 2.527 0 0 1 2.521-2.52 2.527 2.527 0 0 1 2.521 2.52v6.313A2.528 2.528 0 0 1 8.834 24a2.528 2.528 0 0 1-2.521-2.522v-6.313zM8.834 5.042a2.528 2.528 0 0 1-2.521-2.52A2.528 2.528 0 0 1 8.834 0a2.528 2.528 0 0 1 2.521 2.522v2.52H8.834zM8.834 6.313a2.528 2.528 0 0 1 2.521 2.521 2.528 2.528 0 0 1-2.521 2.521H2.522A2.528 2.528 0 0 1 0 8.834a2.528 2.528 0 0 1 2.522-2.521h6.312zM18.956 8.834a2.528 2.528 0 0 1 2.522-2.521A2.528 2.528 0 0 1 24 8.834a2.528 2.528 0 0 1-2.522 2.521h-2.522V8.834zM17.688 8.834a2.528 2.528 0 0 1-2.523 2.521 2.527 2.527 0 0 1-2.52-2.521V2.522A2.527 2.527 0 0 1 15.165 0a2.528 2.528 0 0 1 2.523 2.522v6.312zM15.165 18.956a2.528 2.528 0 0 1 2.523 2.522A2.528 2.528 0 0 1 15.165 24a2.527 2.527 0 0 1-2.52-2.522v-2.522h2.52zM15.165 17.688a2.527 2.527 0 0 1-2.52-2.523 2.526 2.526 0 0 1 2.52-2.52h6.313A2.527 2.527 0 0 1 24 15.165a2.528 2.528 0 0 1-2.522 2.523h-6.313z',
        fill: 'currentColor',
        stroke: 'none'
      }
    ]
  ],
  items: [
    ['path', { d: 'M3.7 7.4 12 3.2l8.3 4.2v9.2L12 20.8 3.7 16.6z' }],
    ['path', { d: 'M3.9 7.5 12 11.8l8.1-4.3M12 11.8v8.9' }]
  ],
  people: [
    ['circle', { cx: 9, cy: 8, r: 3 }],
    ['path', { d: 'M3 20c0-3 2.5-5 6-5s6 2 6 5' }],
    ['path', { d: 'M16 5.5a3 3 0 0 1 0 5.5M18 15c2 .6 3 1.9 3 4' }]
  ],
  repositories: [['path', { d: 'M4.5 19.2V4.8A1.8 1.8 0 0 1 6.3 3h13.2v18H6.3a1.8 1.8 0 0 1 0-3.6h13.2' }]],
  projects: [
    [
      'path',
      {
        d: 'M3.4 7.1A1.8 1.8 0 0 1 5.2 5.3h4.1l2 2h7.5a1.8 1.8 0 0 1 1.8 1.8v7.8a1.8 1.8 0 0 1-1.8 1.8H5.2a1.8 1.8 0 0 1-1.8-1.8z'
      }
    ]
  ],
  settings: [
    [
      'path',
      {
        d: 'M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z'
      }
    ],
    ['circle', { cx: 12, cy: 12, r: 3 }]
  ],

  // Settings sections: one glyph per section, shown in the Settings nav.
  github: [
    [
      'path',
      {
        d: 'M12 .297c-6.63 0-12 5.373-12 12 0 5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61C4.422 18.07 3.633 17.7 3.633 17.7c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 0-1.31.465-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 1.98-.399 3-.405 1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 5.92.42.36.81 1.096.81 2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12',
        fill: 'currentColor',
        stroke: 'none'
      }
    ]
  ],
  // Issue providers: two connected source nodes, distinct from the GitHub mark.
  providers: [
    ['rect', { x: 3.5, y: 4.5, width: 6.5, height: 5.5, rx: 1.6 }],
    ['rect', { x: 14, y: 14, width: 6.5, height: 5.5, rx: 1.6 }],
    ['path', { d: 'M10 7.25h4.5a2 2 0 0 1 2 2V14' }],
    ['circle', { cx: 6.75, cy: 7.25, r: 0.8, fill: 'currentColor', stroke: 'none' }],
    ['circle', { cx: 17.25, cy: 16.75, r: 0.8, fill: 'currentColor', stroke: 'none' }]
  ],
  harness: [
    ['rect', { x: 4, y: 8, width: 16, height: 11, rx: 3 }],
    ['path', { d: 'M12 4v4M8 12.5h.01M16 12.5h.01M9.5 16h5' }]
  ],
  prompt: [
    ['rect', { x: 3, y: 4, width: 18, height: 16, rx: 2.6 }],
    ['path', { d: 'M7 9l3 3-3 3M12.5 15h4.5' }]
  ],
  refresh: [
    ['path', { d: 'M20 11a8 8 0 0 0-14.3-4.1L4 9' }],
    ['path', { d: 'M4 4v5h5' }],
    ['path', { d: 'M4 13a8 8 0 0 0 14.3 4.1L20 15' }],
    ['path', { d: 'M20 20v-5h-5' }]
  ],
  search: [
    ['circle', { cx: 10.5, cy: 10.5, r: 6 }],
    ['path', { d: 'M15 15l4.5 4.5' }]
  ],
  diagnostics: [['path', { d: 'M3.5 12h4l2.2-5.5 4.1 11 2.2-5.5h4.5' }]],
  server: [
    ['rect', { x: 3.5, y: 4.5, width: 17, height: 6, rx: 1.8 }],
    ['rect', { x: 3.5, y: 13.5, width: 17, height: 6, rx: 1.8 }],
    ['path', { d: 'M7 7.5h.01M7 16.5h.01' }]
  ],

  // Actions.
  plus: [['path', { d: 'M12 5v14M5 12h14' }]],
  keyboard: [
    ['rect', { x: 3, y: 6, width: 18, height: 12, rx: 2 }],
    ['path', { d: 'M7 10h.01M10 10h.01M14 10h.01M17 10h.01M8 14h8' }]
  ],
  panel: [
    ['rect', { x: 3, y: 4.5, width: 18, height: 15, rx: 2.6 }],
    ['path', { d: 'M9.1 5.4v13.2' }]
  ],
  // A bar pinned to the bottom: a window with a strip along its foot.
  terminal: [
    ['rect', { x: 3, y: 4, width: 18, height: 16, rx: 2.6 }],
    ['path', { d: 'M3 15.5h18' }],
    ['path', { d: 'M6.5 18h3' }]
  ],
  close: [['path', { d: 'M6 6l12 12M18 6L6 18' }]],

  // Task fields.
  title: [['path', { d: 'M4 7V4h16v3M9 20h6M12 4v16' }]],
  description: [['path', { d: 'M3 6h18M3 10h14M3 14h18M3 18h14' }]],
  status: [['circle', { cx: 12, cy: 12, r: 8 }]],
  priority: [['path', { d: 'M6 21V4h11l-2 3.5L17 11H6' }]],
  deadline: [
    ['rect', { x: 4, y: 5, width: 16, height: 15, rx: 2 }],
    ['path', { d: 'M8 3v4M16 3v4M4 10h16' }]
  ],
  personPlus: [
    ['circle', { cx: 9, cy: 8, r: 3.2 }],
    ['path', { d: 'M3.5 20c0-3 2.3-5 5.5-5s5.5 2 5.5 5' }],
    ['path', { d: 'M18 8v6M15 11h6' }]
  ],
  personCheck: [
    ['circle', { cx: 9, cy: 8, r: 3.2 }],
    ['path', { d: 'M3.5 20c0-3 2.3-5 5.5-5h1.2' }],
    ['path', { d: 'M15 17l2 2 4-4' }]
  ],
  link: [
    ['path', { d: 'M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71' }],
    ['path', { d: 'M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71' }]
  ],
  tag: [
    ['path', { d: 'M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z' }],
    ['circle', { cx: 7.5, cy: 7.5, r: 1 }]
  ]
}

export default {
  props: {
    name: { type: String, required: true },
    size: { type: Number, default: 18 }
  },
  render() {
    const children = (ICONS[this.name] || []).map(([tag, attrs]) => h(tag, attrs))
    return h(
      'svg',
      {
        width: this.size,
        height: this.size,
        viewBox: '0 0 24 24',
        'aria-hidden': 'true',
        fill: 'none',
        stroke: 'currentColor',
        'stroke-width': 2,
        'stroke-linecap': 'round',
        'stroke-linejoin': 'round'
      },
      children
    )
  }
}
</script>
