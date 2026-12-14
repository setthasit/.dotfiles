{{- /* An OpenCode 2 subagent file. Its rules append after the global rules in opencode.json, and the last match wins. */ -}}
{{- $role := index .root.roles .name -}}
{{- $definition := includeTemplate "agent-definition" (dict "name" .name "root" .root) | fromJson -}}
{{- $rules := includeTemplate "opencode-permission-rules" .root | fromJson -}}
{{- $permissions := list -}}
{{- if eq $role.permissions "project-read" -}}
{{-   $permissions = append $permissions (dict "action" "*" "resource" "*" "effect" "deny") -}}
{{-   $permissions = concat $permissions $rules.read -}}
{{-   range list "glob" "grep" "skill" -}}
{{-     $permissions = append $permissions (dict "action" . "resource" "*" "effect" "allow") -}}
{{-   end -}}
{{-   $permissions = concat $permissions $rules.shell $rules.external_directory -}}
{{-   if not $role.reviewer -}}
{{-     range list "webfetch" "websearch" -}}
{{-       $permissions = append $permissions (dict "action" . "resource" "*" "effect" "allow") -}}
{{-     end -}}
{{-   end -}}
{{-   if $role.browser -}}
{{-     range .root.mcpServers -}}
{{-       $permissions = append $permissions (dict "action" (printf "%s_*" .name) "resource" "*" "effect" "allow") -}}
{{-     end -}}
{{-   end -}}
{{- else -}}
{{-   $permissions = append $permissions (dict "action" "subagent" "resource" "*" "effect" "deny") -}}
{{-   range $role.delegates -}}
{{-     $permissions = append $permissions (dict "action" "subagent" "resource" . "effect" "allow") -}}
{{-   end -}}
{{-   $permissions = append $permissions (dict "action" "todowrite" "resource" "*" "effect" (ternary "allow" "deny" $role.todowrite)) -}}
{{- end -}}
{{- if $role.browser -}}
{{-   $permissions = append $permissions (dict "action" "playwright_*" "resource" "*" "effect" "allow") -}}
{{- end -}}
---
description: {{ $definition.description | toJson }}
mode: subagent
model: {{ printf "claude-agent/%s#%s" $definition.model $definition.effort | toJson }}
permissions: {{ $permissions | toJson }}
---

{{ $definition.instructions }}
