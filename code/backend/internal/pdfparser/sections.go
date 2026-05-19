package pdfparser

import (
	"regexp"
	"strings"

	"github.com/almaz03/sciextract-go/internal/model"
)

// sectionPattern maps a compiled regex to a canonical section name.
type sectionPattern struct {
	re   *regexp.Regexp
	name string
}

// Optional numbering prefix: 1. / 2 / III. / A. / §3. / etc.
const numPrefix = `(?:(?:\d+|[IVXLC]+|[A-Z])\.?\s+|§\s*\d+\.?\s+)?`

// wb is a Unicode-aware word boundary replacement for \b.
// Go's RE2 engine does not support \b for non-ASCII (Cyrillic) characters.
const wb = `(?:[^a-zA-Zа-яА-ЯёЁ0-9_]|$)`

// sectionPatterns is the compiled list of heading detectors (English + Russian).
// Order matters: first match wins.
var sectionPatterns []sectionPattern

// excludedSections are sections stripped from extraction output.
var excludedSections = map[string]bool{
	"references":      true,
	"bibliography":    true,
	"appendix":        true,
	"acknowledgments": true,
}

func init() {
	raw := []struct {
		pattern string
		name    string
	}{
		// English
		{`(?i)^` + numPrefix + `abstract` + wb, "abstract"},
		{`(?i)^` + numPrefix + `introduction` + wb, "introduction"},
		{`(?i)^` + numPrefix + `(?:related|prior)\s+works?` + wb, "related work"},
		{`(?i)^` + numPrefix + `(?:background|preliminaries|overview)` + wb, "background"},
		{`(?i)^` + numPrefix + `(?:(?:proposed\s+)?method(?:ology|s)?|(?:our\s+)?approach|framework)` + wb, "methods"},
		{`(?i)^` + numPrefix + `(?:experimental?\s+)?(?:setup|results?|evaluation|experiments?|analysis)` + wb, "results"},
		{`(?i)^` + numPrefix + `discussion` + wb, "discussion"},
		{`(?i)^` + numPrefix + `(?:conclusions?|concluding\s+remarks?|summary(?:\s+and\s+(?:future\s+work|outlook))?|final\s+remarks?)` + wb, "conclusion"},
		{`(?i)^` + numPrefix + `(?:references|bibliography)` + wb, "references"},
		{`(?i)^` + numPrefix + `(?:appendix|appendices)` + wb, "appendix"},
		{`(?i)^` + numPrefix + `acknowledge?ments?` + wb, "acknowledgments"},
		{`(?i)^` + numPrefix + `(?:problem\s+(?:statement|formulation|definition)|motivation)` + wb, "introduction"},
		{`(?i)^` + numPrefix + `future\s+work` + wb, "conclusion"},
		// Russian
		{`(?i)^` + numPrefix + `аннотация` + wb, "abstract"},
		{`(?i)^` + numPrefix + `введение` + wb, "introduction"},
		{`(?i)^` + numPrefix + `обзор\s+литературы` + wb, "related work"},
		{`(?i)^` + numPrefix + `метод(?:ы|ика|ология)?` + wb, "methods"},
		{`(?i)^` + numPrefix + `результат(?:ы)?` + wb, "results"},
		{`(?i)^` + numPrefix + `обсуждение` + wb, "discussion"},
		{`(?i)^` + numPrefix + `заключение` + wb, "conclusion"},
		{`(?i)^` + numPrefix + `список\s+(?:использованных\s+)?(?:источников|литературы)` + wb, "references"},
		{`(?i)^` + numPrefix + `приложение` + wb, "appendix"},
		{`(?i)^` + numPrefix + `(?:постановка\s+задачи|формулировка\s+проблемы)` + wb, "introduction"},
	}

	sectionPatterns = make([]sectionPattern, 0, len(raw))
	for _, r := range raw {
		sectionPatterns = append(sectionPatterns, sectionPattern{
			re:   regexp.MustCompile(r.pattern),
			name: r.name,
		})
	}
}

// detectSection returns the canonical section name if the line matches a known
// heading pattern, and a boolean indicating whether a match was found.
func detectSection(line string) (string, bool) {
	stripped := strings.TrimSpace(line)
	if stripped == "" || len([]rune(stripped)) > 120 {
		return "", false
	}
	for _, sp := range sectionPatterns {
		if sp.re.MatchString(stripped) {
			return sp.name, true
		}
	}
	return "", false
}

// splitIntoSections splits raw text into sections using text-based pattern matching.
// This is the fallback path when font-based detection is not available.
func splitIntoSections(text string) []model.Section {
	return splitIntoSectionsWithPages([]string{text})
}

// splitIntoSectionsWithPages splits page texts into sections and records the
// page interval where each section begins and ends. Page numbers are 1-based.
func splitIntoSectionsWithPages(pages []string) []model.Section {
	type pageLine struct {
		text string
		page int
	}

	var lines []pageLine
	for pageIdx, pageText := range pages {
		for _, line := range strings.Split(pageText, "\n") {
			lines = append(lines, pageLine{text: line, page: pageIdx + 1})
		}
	}

	type sectionBreak struct {
		lineIdx int
		name    string
	}

	var breaks []sectionBreak
	for i, line := range lines {
		if name, ok := detectSection(line.text); ok {
			breaks = append(breaks, sectionBreak{lineIdx: i, name: name})
		}
	}

	if len(breaks) == 0 {
		textParts := make([]string, 0, len(pages))
		for _, page := range pages {
			if trimmed := strings.TrimSpace(page); trimmed != "" {
				textParts = append(textParts, trimmed)
			}
		}
		return []model.Section{
			{Name: "full_text", Text: strings.Join(textParts, "\n\n"), PageStart: 1, PageEnd: len(pages)},
		}
	}

	var sections []model.Section
	for idx, brk := range breaks {
		endLine := len(lines)
		if idx+1 < len(breaks) {
			endLine = breaks[idx+1].lineIdx
		}

		sectionLines := lines[brk.lineIdx+1 : endLine]
		textLines := make([]string, 0, len(sectionLines))
		pageStart := lines[brk.lineIdx].page
		pageEnd := pageStart
		for _, line := range sectionLines {
			textLines = append(textLines, line.text)
			if strings.TrimSpace(line.text) != "" {
				pageEnd = line.page
			}
		}
		sectionText := strings.TrimSpace(strings.Join(textLines, "\n"))

		if sectionText != "" && !excludedSections[brk.name] {
			sections = append(sections, model.Section{
				Name:      brk.name,
				Text:      sectionText,
				PageStart: pageStart,
				PageEnd:   pageEnd,
			})
		}
	}

	return sections
}

// cleanText fixes hyphenation, collapses excessive whitespace.
func cleanText(text string) string {
	// Fix hyphenation across line breaks: "algo-\nrithm" -> "algorithm"
	reHyphen := regexp.MustCompile(`(\w)-\n(\w)`)
	text = reHyphen.ReplaceAllString(text, "${1}${2}")

	// Collapse 3+ newlines into 2
	reNewlines := regexp.MustCompile(`\n{3,}`)
	text = reNewlines.ReplaceAllString(text, "\n\n")

	// Collapse horizontal whitespace runs
	reSpaces := regexp.MustCompile(`[ \t]{2,}`)
	text = reSpaces.ReplaceAllString(text, " ")

	return strings.TrimSpace(text)
}
