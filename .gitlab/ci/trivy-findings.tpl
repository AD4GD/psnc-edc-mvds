{{- range . }}{{ $target := .Target }}
{{- range .Vulnerabilities }}
{{ $target }}: {{ .PkgName }} {{ .VulnerabilityID }} ({{ .Severity }}, fixed in {{ .FixedVersion }})
{{- end }}
{{- range .Misconfigurations }}
{{ $target }}: {{ .ID }} ({{ .Severity }}) {{ .Title }}
{{- end }}
{{- end }}
