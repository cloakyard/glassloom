# Evidence from independent app source

The [134-row inventory](swift-apps.csv) shows the number of Swift source files with a direct call for each catalog name. Each positive cell has a link to one example in that revision. Use these results to check whether a workflow exists beyond Glassloom demos. They measure neither Glassloom adoption nor the frequency of user actions.

## Sample on December 29, 2026

| Application | SwiftUI files | Matched roles |
| --- | ---: | ---: |
| [CodeEdit](https://github.com/CodeEditApp/CodeEdit/tree/fa2aebd86373211c78626074b53ab75010767575) | 339 | 54 |
| [CotEditor](https://github.com/coteditor/CotEditor/tree/ea7b152af125f885b67c54806a436384ffc4162e) | 125 | 61 |
| [IceCubesApp](https://github.com/Dimillian/IceCubesApp/tree/98098b9c4b5928f89f338203193c2bf40ab7f38c) | 266 | 76 |
| [Swiftfin](https://github.com/jellyfin/Swiftfin/tree/72e40d77edae0883d73644e1b44e57bb30d40e4f) | 601 | 68 |

Across 1,331 files, 94 roles had a direct syntax match and 40 did not. All four apps used 32 roles. Of the 40 roles missing from Glassloom’s own desktop starter and app examples, 32 appeared in at least one public app.

| Current tier | Matched roles | No match |
| --- | ---: | ---: |
| Must have | 44 | 1 |
| Good to have | 41 | 12 |
| Post-1.0 | 9 | 27 |

## Decisions this evidence supports

- Keep table and outline behavior. Table appears in [CodeEdit](https://github.com/CodeEditApp/CodeEdit/blob/fa2aebd86373211c78626074b53ab75010767575/CodeEdit/Features/CodeEditUI/Views/KeyValueTable.swift#L138) and [CotEditor](https://github.com/coteditor/CotEditor/blob/ea7b152af125f885b67c54806a436384ffc4162e/CotEditor/Sources/Document%20Window/Inspector/IncompatibleCharactersView.swift#L89). The latter also uses an [CotEditor](https://github.com/coteditor/CotEditor/blob/ea7b152af125f885b67c54806a436384ffc4162e/CotEditor/Sources/Settings%20Window/Panes/ShortcutsSettingsView.swift#L328) hierarchy in shortcut settings.
- Protect swipe and presentation interactions in the shared engine. Both [IceCubesApp](https://github.com/Dimillian/IceCubesApp/blob/98098b9c4b5928f89f338203193c2bf40ab7f38c/Packages/Conversations/Sources/Conversations/List/ConversationsListRow.swift#L115) and [Swiftfin](https://github.com/jellyfin/Swiftfin/blob/72e40d77edae0883d73644e1b44e57bb30d40e4f/Shared/Views/SelectUserView/Components/SelectUserView%2BListView.swift#L97) have swipe actions. Their use matters even though the standalone catalog role has a later priority.
- Check indirect use before pruning. The sample contains no Settings scene constructor, yet [CodeEdit](https://github.com/CodeEditApp/CodeEdit/blob/fa2aebd86373211c78626074b53ab75010767575/CodeEdit/Features/Settings/SettingsView.swift) has a settings screen. [Swiftfin](https://github.com/jellyfin/Swiftfin/blob/72e40d77edae0883d73644e1b44e57bb30d40e4f/Swiftfin/Views/VideoPlayer/PlaybackControls/Components/PlaybackProgress.swift#L157) uses the phaseAnimator modifier instead of constructing PhaseAnimator. Material shorthand appears in all four apps.
- On the Web, two independent examples illustrate why rare references still matter. [Plunk analytics](https://github.com/useplunk/plunk/blob/2dbc348156939d4cfbbd9723eddb22a1d879ef8f/apps/web/src/components/analytics/AnalyticsFilters.tsx#L96-L103) uses a calendar for date ranges. [OpenStatus](https://github.com/openstatusHQ/openstatus/blob/cfc0d0158404835127c02c56279c3b1e4a21b5fe/apps/dashboard/src/components/forms/api-key/form.tsx#L169-L198) uses one for key expiry. These cases support a date picker. Neither establishes a need for a separate control to select arbitrary, disconnected dates.
- The project has direct requests for [field customization](https://github.com/cloakyard/glassloom/issues/26) and [cross-platform rendering](https://github.com/cloakyard/glassloom/issues/7). The [Web editor integration plan](https://github.com/cloakyard/glassloom/issues/25) comes from the project owner. No issue count establishes market share.

## Limits of the count

The sample covers two Mac editors, a social client and a media client. We scanned Swift files explicitly importing SwiftUI at the linked revisions, including extension and shared targets. We excluded package manifests, test and UI test directories, preview, mock, fixture, sample, generated and vendor folders, tooling, fastlane and SwiftfinMacros. A SwiftSyntax visitor skipped Preview macros, preview providers and simple debug-only clauses. It counted a file at most once per role. Uppercase names match direct constructors and explicit initializers. Lowercase names match member calls. No app code was built or executed.

This is a syntactic sample. A matching method or type can be app-defined. Different names, type aliases, protocol defaults, platform wrappers and custom views can hide real uses. Conditional branches can appear without being active on a particular device. The app sample does not represent all developers.
