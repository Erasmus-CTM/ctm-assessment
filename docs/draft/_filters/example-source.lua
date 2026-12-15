-- Shows the exact source of every live example directly under it.
--
-- The documentation has one rule: an example runs on the page and its source is right below, so
-- what you read is what runs. This filter runs before the package's filters (see _quarto.yml), so it
-- sees the block as the author wrote it. It adds, under each block:
--   * a ```{math-exercise}, ```{py-exercise}, ```{pyodide-python}, ```{.stack-question} or ```{.jsxgraph} block
--   * a ::: {.example-file src="_examples/policy.yml" lang="yaml"} div, which becomes the file's text
--     (policy YAML, .py files and whole activities that an example needs; src is a path from the project root)
-- An activity (::: {.ai-feedback}) is not shown from the page: the page keeps it in _examples/NAME.qmd, runs it with
--   {{< include _examples/NAME.qmd >}}
-- and shows it with an example-file div (lang="markdown") that names the same file. The text shown is then the file itself, byte
-- for byte, and not Pandoc's re-writing of it. The filter adds no source of its own inside an activity.
-- The source is a plain code block, so Quarto gives it a copy button. HTML output only.
local EXERCISES = {'math-exercise', 'py-exercise', 'pyodide-python'}
local CLASSES = {'stack-question', 'jsxgraph'}

local function label(text)
  return pandoc.Para({pandoc.Strong({pandoc.Str(text)})})
end

local function source_block(markdown, language)
  local block = pandoc.CodeBlock(markdown, pandoc.Attr('', {language or 'markdown'}))
  return pandoc.Div({label('Source of this example. Copy it into your own page.'), block}, pandoc.Attr('', {'example-source'}))
end

-- A fence long enough that it cannot end inside the text.
local function fenced(opening, text)
  local longest = 0
  for ticks in text:gmatch('`+') do longest = math.max(longest, #ticks) end
  local fence = string.rep('`', math.max(3, longest + 1))
  return fence .. opening .. '\n' .. text .. '\n' .. fence
end

local function opening_of(el)
  for _, name in ipairs(EXERCISES) do
    if el.classes:includes('{' .. name .. '}') or el.classes:includes(name) then return '{' .. name .. '}' end
  end
  for _, name in ipairs(CLASSES) do
    if el.classes:includes(name) then
      local args = {'.' .. name}
      for _, class in ipairs(el.classes) do if class ~= name then table.insert(args, '.' .. class) end end
      if el.identifier ~= '' then table.insert(args, '#' .. el.identifier) end
      for key, value in pairs(el.attributes) do table.insert(args, key .. '="' .. tostring(value):gsub('"', '\\"') .. '"') end
      return '{' .. table.concat(args, ' ') .. '}'
    end
  end
end

local function code(el)
  if not quarto.doc.is_format('html') then return nil end
  local opening = opening_of(el)
  if not opening then return nil end
  return {el, source_block(fenced(opening, el.text))}
end

local function div(el)
  if not quarto.doc.is_format('html') then return nil end
  if el.classes:includes('example-file') then
    local path = el.attributes['src']
    assert(path, 'example-file needs src="path from the project root"')
    local base = quarto.project.directory or pandoc.path.directory(quarto.doc.input_file)
    local file = io.open(pandoc.path.join({base, path}), 'rb')
    assert(file, 'example-file: cannot read ' .. path)
    local text = file:read('*a'); file:close()
    local name = pandoc.path.filename(path)
    return pandoc.Div({pandoc.Para({pandoc.Strong({pandoc.Str('File ' .. name)})}),
      pandoc.CodeBlock((text:gsub('\n$', '')), pandoc.Attr('', {el.attributes['lang'] or 'text'}))}, pandoc.Attr('', {'example-source'}))
  end
  if el.classes:includes('ai-feedback') then
    -- false: do not look inside, so a fenced exercise in the activity gets no source block of its own;
    -- the activity's source is the example-file that sits next to its include
    return el, false
  end
end

return {{traverse = 'topdown', CodeBlock = code, Div = div}}
