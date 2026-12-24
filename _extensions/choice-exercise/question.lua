-- Reads the Markdown of one ```{.choice-exercise} block into its parts (AGPL-3.0-or-later).
--
-- The question syntax is quizdown's: a question, then options with boxes.
--
--   Which matrix is singular?
--   > A hint: a quote before the options.
--
--   1. [ ] the identity matrix          numbered options: the student chooses one
--      > A note on this option: a quote directly below it.
--   2. [x] the zero matrix              bullets (- or *): the student chooses any number
--
--   An explanation: text after the options, shown with a right answer.
--
-- The parts are cut out line by line, before Pandoc reads them, so that the marks of the right
-- options never reach the page and a mistake can be reported with the author's own line. Each
-- part stays Markdown; choice-exercise.lua gives it to Quarto.
--
-- read(text) returns {stem, hints, options = {{correct, text, note, line}}, explanation, multiple, problems}.
-- The module uses no Pandoc or Quarto function.
local M = {}

local QUOTE = "^%s*> ?"
-- Words that open a hint. Under the last option they most likely belong to the whole question.
local HINT_WORDS = {"hint", "hints", "tip", "tipp", "hinweis", "tips"}

local function indentOf(line) return #line:match("^ *") end

-- Without the indentation that all lines share; tabs at the start of a line count as four columns.
local function dedent(text)
  local lines, least = {}, nil
  for line in (text:gsub("\r\n?", "\n") .. "\n"):gmatch("([^\n]*)\n") do
    line = line:gsub("^[ \t]+", function(space) return (space:gsub("\t", "    ")) end)
    -- A no-break space (Option+Space on a Mac) looks like a space, but Markdown does not read a list or a box with it.
    local head = line:match("^[ \194\160]*[%-%*%+][ \194\160]+%[[^%]]*%][ \194\160]*")
      or line:match("^[ \194\160]*%d+[%.%)][ \194\160]+%[[^%]]*%][ \194\160]*")
    if head and head:find("\194\160", 1, true) then line = head:gsub("\194\160", " ") .. line:sub(#head + 1) end
    if line:match("%S") then least = math.min(least or math.huge, indentOf(line)) else line = "" end
    lines[#lines + 1] = line
  end
  for i, line in ipairs(lines) do lines[i] = line:sub((least or 0) + 1) end
  return lines
end

-- A list item: its marker, whether it is numbered, and the rest of the line.
local function item(line)
  local lead, marker, space, rest = line:match("^( *)([%-%*%+])( +)(.*)$")
  local numbered = false
  if not lead then
    lead, marker, space, rest = line:match("^( *)(%d+[%.%)])( +)(.*)$")
    numbered = true
  end
  if not lead then return nil end
  -- As in Markdown, more than four spaces after the marker do not move the text column.
  local column = #lead + #marker + (#space > 4 and 1 or #space)
  return {indent = #lead, marker = marker, numbered = numbered, column = column, rest = rest}
end

local function box(rest)
  local mark, text = rest:match("^%[([ xX])%]%s+(.*)$")
  if not mark then mark, text = rest:match("^%[([ xX])%]()$"), "" end
  if mark then return mark ~= " ", text end
  return nil
end

-- A box that Markdown does not read as one: [], [ x], [x ], [*], [v], [✓], and [x]text without a space.
local function brokenBox(rest)
  local inside = rest:match("^%[([^%]]*)%]%s") or rest:match("^%[([^%]]*)%]$") or rest:match("^%[([ xX])%][^%(%[{:]")
  if not inside or #inside > 4 then return false end
  return inside:gsub("✓", ""):gsub("✔", ""):gsub("[ xXvV%*]", "") == ""
end

local function join(lines)
  local first, last = 1, #lines
  while first <= last and lines[first] == "" do first = first + 1 end
  while last >= first and lines[last] == "" do last = last - 1 end
  return table.concat(lines, "\n", first, last)
end

local function short(line)
  line = line:match("^%s*(.-)%s*$")
  if (utf8.len(line) or #line) > 60 then line = line:sub(1, (utf8.offset(line, 58) or 58) - 1) .. "…" end
  return "`" .. line .. "`"
end

local function opensWithHint(note)
  local word = note:match("^[%*_]*(%a+)[%*_]*%s*:")
  if not word then return false end
  for _, known in ipairs(HINT_WORDS) do if word:lower() == known then return true end end
  return false
end

-- The fence that opens a code block on this line: its character and length.
local function opening(line)
  local run, info = line:match("^%s*([`~]+)(.*)$")
  local char = run and run:sub(1, 1)
  if run and #run >= 3 and run == char:rep(#run) and not (char == "`" and info:find("`", 1, true)) then return char, #run end
  return nil
end

-- Whether a formula in $$ is still open after this line.
local function opensFormula(line)
  local _, marks = line:gsub("`[^`]*`", ""):gsub("\\%$", ""):gsub("%$%$", "")
  return marks % 2 == 1
end

-- Without HTML comments, which can hold anything. A comment over several lines ends at its -->.
local function withoutComments(lines)
  local out, char, length, comment = {}, nil, 0, false
  for _, line in ipairs(lines) do
    local whole = line
    if comment then
      local after = line:match("%-%->(.*)$")
      if after then comment, line = false, after else line = nil end
    end
    if line and not char then
      line = line:gsub("<!%-%-.-%-%->", "")
      local before = line:gsub("`[^`]*`", function(code) return ("."):rep(#code) end):match("^(.-)<!%-%-")
      if before then comment, line = true, line:sub(1, #before) end
      char, length = opening(line)
    elseif line then
      local close = line:match("^%s*([`~]+)%s*$")
      if close and #close >= length and close == char:rep(#close) then char = nil end
    end
    -- A line that held only a comment goes; an empty line would end a list or a quote.
    if line and (line:match("%S") or whole == "") then out[#out + 1] = line end
  end
  return out
end

function M.read(text)
  local question = {hints = {}, options = {}, problems = {}, warnings = {}}
  local stem, explanation = {}, {}
  local options, current = question.options, nil
  local late = {}            -- quotes at the margin after an option: a note if another option follows, else hints
  local part = "stem"        -- stem, option, explanation
  local quote = nil          -- the lines of the quote being read, for a line that continues it
  local blank = true         -- the line before was empty
  local fence = nil          -- {char, length, target, column}: an open code block
  local formula = false      -- inside $$ ... $$ over several lines
  local marginNotes = false  -- an option's note stands at the margin, after an empty line
  local numbered, extra = nil, false

  local function problem(message) question.problems[#question.problems + 1] = message end
  local function target()
    if part == "option" then return current.text end
    return part == "stem" and stem or explanation
  end
  local function add(line)
    local lines = target()
    if part == "option" then line = line:sub(math.min(indentOf(line), current.column) + 1) end
    lines[#lines + 1] = line
  end

  local function openFence(line, column)
    local char, length = opening(line)
    if char then fence = {char = char, length = length, target = target(), column = column} end
  end

  for _, line in ipairs(withoutComments(dedent(text))) do
    -- Markdown ends a formula at an empty line, so one that is never closed cannot swallow the options.
    if formula and line == "" then formula = false end
    if fence then
      fence.target[#fence.target + 1] = line:sub(math.min(indentOf(line), fence.column) + 1)
      local close = line:match("^%s*([`~]+)%s*$")
      if close and close:sub(1, 1) == fence.char and #close >= fence.length and close == fence.char:rep(#close) then fence = nil end
      blank = false
    elseif formula then
      add(line)
      formula = not opensFormula(line)
    elseif line == "" then
      if quote then quote[#quote + 1] = "" else add("") end
      blank = true
    else
      local entry = item(line)
      local inside = part == "option" and entry and entry.indent >= current.column
      local correct, rest
      if entry and not inside then correct, rest = box(entry.rest) end
      if correct ~= nil then
        if part == "explanation" and not extra then
          extra = true
          problem("has options in two places, the second time at " .. short(line)
            .. ". Indent text that belongs to an option as far as the option's own text.")
        end
        if numbered == nil then numbered = entry.numbered
        elseif numbered ~= entry.numbered and not question.mixed then
          question.mixed = true
          problem("mixes numbered options and bullets, at " .. short(line)
            .. ". Use numbers when one answer is right and bullets when several can be.")
        end
        for _, lines in ipairs(late) do
          marginNotes = true
          current.note = current.note or {}
          if #current.note > 0 then current.note[#current.note + 1] = "" end
          for _, value in ipairs(lines) do current.note[#current.note + 1] = value end
        end
        late = {}
        current = {correct = correct, text = {rest}, column = entry.column, line = line}
        options[#options + 1] = current
        part, quote, blank = "option", nil, false
        openFence(rest, entry.column)
        formula = not fence and opensFormula(rest)
      elseif entry and not inside and brokenBox(entry.rest) then
        question.broken = true
        problem("has a box that is not understood, at " .. short(line) .. ". Write [x] for a right option and [ ] for the others.")
        quote, blank = nil, false
      elseif entry and not inside and part == "option" then
        question.broken = true
        problem("has a list item without a box, at " .. short(line) .. ". Write [x] or [ ] in front of an option. Indent a list inside"
          .. " an option as far as the option's own text, and start an explanation with a sentence.")
        quote, blank = nil, false
      elseif line:match("^%s*#|%s*[%w%-]+%s*:") then
        problem("has " .. short(line) .. " below the first line of the question. Write these lines at the top of the block.")
      elseif line:match(QUOTE) and part ~= "explanation" then
        local value = line:gsub(QUOTE, "", 1)
        if not (quote and not blank) then
          if part == "stem" then
            quote = {}
            question.hints[#question.hints + 1] = quote
          elseif blank and indentOf(line) == 0 then
            quote = {}
            late[#late + 1] = quote
          else
            current.note = current.note or {}
            quote = current.note
            if #quote > 0 and quote[#quote] ~= "" then quote[#quote + 1] = "" end
          end
        end
        quote[#quote + 1] = value
        blank = false
      elseif line:match("^ ? ? ?#+%s") and part ~= "stem" and not (part == "option" and indentOf(line) >= current.column) then
        problem("has more than one question, the second at " .. short(line) .. ". Give each question its own block.")
        break
      elseif quote and not blank and not entry and not line:match("^%s*[`~][`~][`~]") then
        quote[#quote + 1] = line:match("^%s*(.*)$")   -- a quote that goes on without its >
      else
        quote = nil
        if part == "option" and blank and indentOf(line) == 0 then part = "explanation" end
        add(line)
        openFence(line, part == "option" and current.column or 0)
        formula = not fence and opensFormula(line)
        blank = false
      end
    end
  end

  -- The same layout as the other options' notes, so this is most likely the last option's note. As a hint, every
  -- student could open it before answering.
  if marginNotes and #late > 0 and not current.note then
    problem("has a quote after the last option, " .. short("> " .. (late[1][1] or "")) .. ", that can be its note or a hint."
      .. " Indent it for a note, as far as the option's text, or write a hint above the options.")
  end
  for _, lines in ipairs(late) do question.hints[#question.hints + 1] = lines end
  for i, lines in ipairs(question.hints) do question.hints[i] = join(lines) end
  for _, option in ipairs(options) do
    option.text = join(option.text)
    option.note = option.note and join(option.note) or nil
    if option.note == "" then option.note = nil end
    option.column = nil
  end
  question.stem, question.explanation = join(stem), join(explanation)
  question.multiple = numbered == false

  -- What the author has to correct. Reported together, for the whole page.
  if question.stem:match("^%-%-%-+%s*\n") then
    problem("starts with a --- block of settings. Write settings as `#| key: value` lines at the top of the block.")
  end
  if #options == 0 then
    if #question.problems == 0 then
      local list = ("\n" .. question.stem):match("\n%s*%d+[%.%)] ")
      problem("has no options. Write each option on its own line, as `1. [x] right` and `2. [ ] wrong`."
        .. (list and " To let students put a list in order, use a .parsons list in a math-exercise block." or "")
        .. (fence and " A code block in it is not closed." or ""))
    end
    return question
  end
  if fence then problem("has a code block that is not closed. Fences inside the block need ~~~, or the block itself four backticks.") end
  if question.stem == "" then problem("has no question. Write it above the options.") end
  if #options == 1 and not question.broken then problem("has only one option.") end
  local right = 0
  for _, option in ipairs(options) do
    if option.correct then right = right + 1 end
    if option.text == "" then problem("has an option without text, at " .. short(option.line) .. ".") end
  end
  if right == 0 and not question.broken then problem("has no right option. Mark it with [x].") end
  if right > 1 and numbered and not question.mixed then
    problem("has " .. right .. " right options in a numbered list, where students can choose only one. Use bullets: `- [x]`.")
  end
  local last = options[#options]
  if last.note and opensWithHint(last.note) then
    question.warnings[#question.warnings + 1] = "the hint under the last option, " .. short(last.note:match("^[^\n]*"))
      .. ", is a note on that option. Put a hint for the whole question above the options."
  end
  return question
end

return M
