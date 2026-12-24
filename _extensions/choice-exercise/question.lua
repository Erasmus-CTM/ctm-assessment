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
-- read(text, true) reads an order-exercise: a numbered list without boxes is the right order, and a bullet below it is a
-- step that does not belong (correct = false).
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
    -- A no-break space (Option+Space on a Mac) or a tab looks like a space, but no list or box is read with it here.
    local gap, some = "[ \t\194\160]*", "[ \t\194\160]+"
    local head = line:match("^" .. gap .. "[%-%*%+]" .. some .. "%[[^%]]*%]" .. gap) or line:match("^" .. gap .. "%d+[%.%)]" .. some .. "%[[^%]]*%]" .. gap)
    if head and head:find("[\t\160]") then line = head:gsub("\194\160", " "):gsub("\t", " ") .. line:sub(#head + 1) end
    if not line:gsub("\194\160", ""):match("%S") then line = "" end
    if line ~= "" then least = math.min(least or math.huge, indentOf(line)) end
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

-- The lines as one text. Pandoc reads ~~~ directly under a line of text as struck-out text, so an empty line goes between.
local function join(lines)
  local out, char, length = {}, nil, 0
  for _, line in ipairs(lines) do
    local run = char and line:match("^%s*([`~]+)%s*$")
    if run and #run >= length and run == char:rep(#run) then char = nil
    elseif not char then
      char, length = opening(line)
      if char == "~" and #out > 0 and out[#out] ~= "" then out[#out + 1] = "" end
    end
    if line ~= "" or #out > 0 then out[#out + 1] = line end
  end
  while out[#out] == "" do out[#out] = nil end
  return table.concat(out, "\n")
end

-- The line with dots in place of its inline code, whose signs mean nothing here.
local function masked(line)
  local at = 1
  while true do
    local from, to = line:find("`+", at)
    if not from then return line end
    local first, last = line:find("`+", to + 1)
    while first and last - first ~= to - from do first, last = line:find("`+", last + 1) end
    if last then line = line:sub(1, from - 1) .. ("."):rep(last - from + 1) .. line:sub(last + 1) end
    at = (last or to) + 1
  end
end

-- Whether a formula in $$ is still open after this line.
local function opensFormula(line)
  local _, marks = masked(line):gsub("\\%$", ""):gsub("%$%$", "")
  return marks % 2 == 1
end

-- Without HTML comments, which can hold anything. A comment over several lines ends at its -->. In code, also in the
-- code of an option's first line or of a quote, a comment is text. Also returns whether a comment is still open at the end.
local function withoutComments(lines)
  local out, comment = {}, false
  local char, length, quoted = nil, 0, false
  for _, line in ipairs(lines) do
    local whole = line
    if comment then
      line = line:match("%-%->(.*)$")
      comment = line == nil
    end
    if line then
      local inside, marks = line:gsub(QUOTE, "", 1)
      if char and quoted and marks == 0 then char = nil end  -- a quote ends its code
      if char then
        local close = (quoted and inside or line):match("^%s*([`~]+)%s*$")
        if close and #close >= length and close == char:rep(#close) then char = nil end
      else
        local from, to = masked(line):find("<!%-%-.-%-%->")
        while from do
          line = line:sub(1, from - 1) .. line:sub(to + 1)
          from, to = masked(line):find("<!%-%-.-%-%->")
        end
        from = masked(line):find("<!%-%-")
        if from then comment, line = true, line:sub(1, from - 1) end
        inside, marks = line:gsub(QUOTE, "", 1)
        local entry = item(inside)
        if entry then
          local correct, first = box(entry.rest)
          if correct ~= nil then inside = first end
        end
        char, length = opening(inside)
        quoted = marks > 0
      end
    end
    -- A line that held only a comment goes; an empty line would end a list or a quote.
    if line and (line:match("%S") or whole == "") then out[#out + 1] = line end
  end
  return out, comment
end

function M.read(text, order)
  local question = {hints = {}, options = {}, problems = {}, warnings = {}}
  local stem, explanation = {}, {}
  local options, current = question.options, nil
  local late = {}            -- quotes at the margin after an option: a note if another option follows, else hints
  local part = "stem"        -- stem, option, explanation
  local quote = nil          -- the lines of the quote being read, for a line that continues it
  local blank = true         -- the line before was empty
  local fence = nil          -- {char, length, target, column}: an open code block
  local formula = false      -- inside $$ ... $$ over several lines
  local divs = 0             -- open ::: blocks
  local bare = nil           -- the line before, when it is a list item without a box in the question: {line, numbered}
  local code = false         -- in an indented code block of the question, which starts after an empty line
  local footnotes, footnote = {}, nil  -- the texts of [^name]: by name, and the one being read
  local links = {}           -- the lines [name]: address by name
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

  -- A footnote's text can stand anywhere in the block. As in Markdown, it goes on until a line that is not indented
  -- follows an empty one.
  local function ofFootnote(line, entry)
    if fence or formula then return false end
    local name = line:match("^%s*%[%^([^%]%s]+)%]:")
    if name then
      footnote = {line:match("^%s*(.*)$")}
      footnotes[name], blank = footnote, false
    elseif not footnote then return false
    elseif line == "" or indentOf(line) >= 4 or not (blank or entry) then
      footnote[#footnote + 1] = line
      blank = line == ""
    else
      footnote = nil
      return false
    end
    return true
  end
  -- Each part is read by itself, so it gets the texts of its footnotes and the addresses of its [text][name] links.
  local function complete(part)
    local added = {}
    for name in part:gmatch("%[%^([^%]%s]+)%]") do
      if footnotes[name] and not added[name] then part = part .. "\n\n" .. join(footnotes[name]) end
      added[name] = true
    end
    local addresses = {}
    for name in part:gmatch("%[([^%^%[%]][^%[%]]*)%]") do
      name = name:lower()
      if links[name] and not addresses[name] then addresses[#addresses + 1] = links[name] end
      addresses[name] = true
    end
    return part .. (#addresses > 0 and "\n\n" .. table.concat(addresses, "\n") or "")
  end

  local lines, open = withoutComments(dedent(text))
  local uses, addressed = {}, false  -- the [name] that stand elsewhere in the block; the line before was an address
  for i, line in ipairs(lines) do
    if order then lines[i] = line:gsub("^( *%d+[%.%)])\194\160", "%1 ") end
    for name in line:gsub("^%s*%[[^%[%]]*%]:", ""):gmatch("%[([^%^%[%]][^%[%]]*)%]") do uses[name:lower()] = true end
  end
  if open then problem("has a comment that is not closed. Write --> at its end, or put <!-- between ` signs to show it.") end
  for _, line in ipairs(lines) do
    -- Markdown ends a formula at an empty line, so one that is never closed cannot swallow the options.
    if formula and line == "" then formula = false end
    if line ~= "" then code = indentOf(line) >= 4 and (blank or code) end
    -- The number of a step without text yet is a step, not the end of the line above.
    local entry = not fence and item(order and line:match("^ *[%-%*%+%d]+[%.%)]?$") and line .. " " or line) or nil
    local inside = part == "option" and entry and entry.indent >= current.column
    local correct, rest
    if entry and not inside then
      if not order then correct, rest = box(entry.rest)
      elseif entry.numbered or part == "option" then correct, rest = entry.numbered, entry.rest end
    end
    if formula and correct ~= nil then
      formula = false
      problem("has a formula that is not closed before " .. short(line) .. ". Write $$ on both sides of it.")
    end
    local address = not fence and not formula and (line:match("^ ? ? ?%[([^%^%[%]][^%[%]]*)%]:%s*%S+%s*$")
      or line:match("^ ? ? ?%[([^%^%[%]][^%[%]]*)%]:%s*%S+%s+[\"'(].*[\"')]%s*$"))
    -- Below text it is one only when a link uses it; Markdown takes it for text there.
    if address and not (blank or addressed) and not uses[address:lower()] then address = nil end
    addressed = address ~= nil and address ~= false
    if ofFootnote(line, entry) then quote = nil
    elseif address then links[address:lower()] = line:match("^%s*(.*)$")
    elseif fence then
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
      if line:match("^%s*:::+%s*[^:%s]") then divs = divs + 1 elseif line:match("^%s*:::+%s*$") then divs = math.max(0, divs - 1) end
      if correct ~= nil then
        if part == "explanation" and not extra then
          extra = true
          problem(order and ("has a second numbered list, at " .. short(line) .. ". Keep all steps in one list, without text between them.")
            or ("has options in two places, the second time at " .. short(line)
              .. ". Indent text that belongs to an option as far as the option's own text."))
        end
        if numbered == nil then numbered = entry.numbered
        elseif numbered ~= entry.numbered and not question.mixed and not order then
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
        if #options == 0 and bare and bare.numbered == entry.numbered and not blank and not order then
          problem("has a list item without a box, at " .. short(bare.line) .. ". Write [x] or [ ] in front of an option, and an empty line below"
            .. " a list that belongs to the question.")
        end
        current = {number = entry.numbered and tonumber(line:match("%d+")), correct = correct, text = {rest}, column = entry.column, line = line}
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
      elseif line:match("^%s*#|") then
        problem("has " .. short(line) .. ", which is not a `#| key: value` line.")
      -- In the question, a > in an indented code block or in a ::: block belongs to that block.
      elseif line:match(QUOTE) and part ~= "explanation" and (part ~= "stem" or divs == 0 and not code) then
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
      elseif line:match("^ ? ? ?#+%s") and part ~= "stem" and divs == 0 and not (part == "option" and indentOf(line) >= current.column) then
        problem("has more than one question, the second at " .. short(line) .. ". Give each question its own block. In an explanation,"
          .. " write **bold** text in place of a heading.")
        break
      elseif quote and not blank and not entry and not line:match("^%s*[`~][`~][`~]") then
        quote[#quote + 1] = line:match("^%s*(.*)$")   -- a quote that goes on without its >
      else
        if part == "option" and order and line:match("^%s*%d+[%.%)][^%s%d]") then
          question.broken = true
          problem("has a number without a space behind it, at " .. short(line) .. ". Write `2. ` with a space, or begin the line with a word.")
        end
        bare = part == "stem" and entry and {line = line, numbered = entry.numbered} or nil
        if part == "option" and blank and indentOf(line) < current.column then part = "explanation"
        elseif quote and blank then add("") end  -- the empty line before it went to the quote
        -- Not [x](address), [x][name] or []{.class}.
        local after = line:match("^%s*[%-%*%+%d%.%)]*%[[ xX]?%](.?)")
        if part == "option" and not order and after and not after:match("[%(%[{]") then
          problem("has a box that does not start a list item, at " .. short(line) .. ". Write `- ` or `1. ` in front of it, with the space.")
        end
        quote = nil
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
  for i, lines in ipairs(question.hints) do question.hints[i] = complete(join(lines)) end
  for _, option in ipairs(options) do
    option.text = complete(join(option.text))
    option.note = option.note and complete(join(option.note)) or nil
    if option.note == "" then option.note = nil end
    option.column = nil
  end
  question.stem, question.explanation = complete(join(stem)), complete(join(explanation))
  question.multiple = numbered == false

  -- What the author has to correct. Reported together, for the whole page.
  if question.stem:match("^%-%-%-+%s*\n") then
    problem("starts with a --- block of settings. Write settings as `#| key: value` lines at the top of the block.")
  end
  if order then
    local seen, steps = {}, 0
    if fence then problem("has a code block that is not closed.") end
    if question.stem == "" then problem("has no question. Write it above the list.") end
    for _, step in ipairs(options) do
      if step.correct then steps = steps + 1 end
      if box(step.text) ~= nil then
        problem("has a box, at " .. short(step.line) .. ". The numbers give the right order. For options with boxes use a choice-exercise block.")
      elseif step.text == "" then problem("has a step without text, at " .. short(step.line) .. ".")
      elseif seen[step.text] then problem("has the same step twice: " .. short(step.text) .. ". Students cannot tell the two apart.") end
      if step.note then problem("has a quote under a step, at " .. short(step.line) .. ". Write a hint above the list, and an explanation below it without >.") end
      seen[step.text] = true
    end
    -- 1. 1. 1. is a list too, and 1. 2. 2. 3. is one with a step put in later. Any other jump is a slip that changes the answer.
    local numbers, inOrder = {}, true
    for _, step in ipairs(options) do
      local last = numbers[#numbers]
      if step.number then
        numbers[#numbers + 1] = step.number
        inOrder = inOrder and (not last or step.number == last or step.number == last + 1)
      end
    end
    if not inOrder and not question.broken then
      problem("numbers its steps " .. table.concat(numbers, ", ") .. ". Write them in the right order, as 1., 2., 3., and begin no line of the question with a number and a dot.")
    end
    if steps < 2 then problem("needs a numbered list with at least two steps, in the right order: `1. first` and `2. second`.") end
    return question
  end
  if #options == 0 then
    if #question.problems == 0 then
      local list = ("\n" .. question.stem):match("\n%s*%d+[%.%)] ")
      problem("has no options. Write each option on its own line, as `1. [x] right` and `2. [ ] wrong`."
        .. (list and " To let students put a list in order, use an order-exercise block." or "")
        .. (fence and " A code block in it is not closed: write ~~~ around the code, or four backticks around the question." or ""))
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
