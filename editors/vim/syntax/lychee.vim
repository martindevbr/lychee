" Vim syntax file
" Language:   Lychee (.lych)
" Maintainer: martindevbr
" License:    MIT

if exists("b:current_syntax")
  finish
endif

let s:cpo_save = &cpo
set cpo&vim

syn case match

" Keywords ------------------------------------------------------------------
syn keyword lycheeConditional if else match
syn keyword lycheeRepeat      while for in
syn match   lycheeRepeat      "\<parallel\ze\s\+for\>"
syn keyword lycheeStatement   return break continue assert
syn match   lycheeStatement   "\<\%(err\)\?defer\ze\s\+[A-Za-z_{]"
syn keyword lycheeException   fail catch or
syn keyword lycheeStructure   struct enum
syn keyword lycheeKeyword     fn const global var extern
syn keyword lycheeInclude     import
syn keyword lycheeBoolean     true false
syn keyword lycheeNone        none

" Types and built-in functions ---------------------------------------------
syn keyword lycheeType int float byte bool str ptr i32 f32 u8 i8 u16 i16 u32 wchar map
syn keyword lycheeBuiltin print println len parse_int parse_float sqrt min max abs
syn keyword lycheeBuiltin floor ceil round fmt random append remove contains make
syn keyword lycheeBuiltin sort_ints sort_strs sort has delete keys split join trim
syn keyword lycheeBuiltin lower upper lines is_digits is_utf8 is_digit is_letter is_space replace find find_from starts_with ends_with
syn keyword lycheeBuiltin chr bytes repeat pad_left pad_right args read_line env
syn keyword lycheeBuiltin time_ms unix_time sleep exit flush push live_objects

" Names: user types, constants, variants ----------------------------------
syn match lycheeTypeName  "\<\u\w*\>"
syn match lycheeConstName "\<\u[A-Z0-9_]*\>"
syn match lycheeVariant   "\<\u\w*\ze\s*("
syn match lycheeStructLit "\<\u\w*\ze\s*{"
syn match lycheeDefName   "\%(\<\%(struct\|enum\)\s\+\)\@<=\h\w*"
syn match lycheeFuncCall  "\%(\<fn\s\+\)\@<!\<\l\w*\ze\s*("
syn match lycheeFuncDef   "\%(\<fn\s\+\)\@<=\h\w*"
syn match lycheeField     "\.\@<!\.\zs\h\w*\>"
syn match lycheeMethod    "\.\@<!\.\zs\h\w*\ze\s*("
syn match lycheeLabel     "\<\h\w*\ze\s*:=\@!"
syn match lycheePlaceholder "\<_\>"

" Test blocks ---------------------------------------------------------------
syn match lycheeTestHead "^\s*test\s\+\"[^\"]*\"" contains=lycheeTestWord,lycheeTestName
syn match lycheeTestWord "\<test\>" contained
syn match lycheeTestName "\"[^\"]*\"" contained

" Numbers -------------------------------------------------------------------
syn match lycheeNumber "\<\d[0-9_]*\>"
syn match lycheeFloat  "\<\d[0-9_]*[eE][+-]\=\d\+\>"
syn match lycheeFloat  "\<\d[0-9_]*\.\d[0-9_]*\%([eE][+-]\=\d\+\)\=\>"
syn match lycheeNumber "\<0[xX][0-9a-fA-F_]\+\>"

" Characters and strings ----------------------------------------------------
syn match lycheeChar "'\%(\\[ntr0\\"'$]\|[^'\\]\)'"
syn match lycheeEscape contained "\\[ntr0\\\"'$]"
syn match lycheeEscapeError contained "\\[^ntr0\\\"'$]"

" The text between ${ and } is code. It can hold nested braces and strings.
syn cluster lycheeExpr contains=lycheeConditional,lycheeRepeat,lycheeStatement,lycheeException,lycheeKeyword,lycheeBoolean,lycheeNone,lycheeType,lycheeBuiltin,lycheeTypeName,lycheeConstName,lycheeVariant,lycheeStructLit,lycheeFuncCall,lycheeField,lycheeMethod,lycheePlaceholder,lycheeNumber,lycheeFloat,lycheeChar,lycheeOperator,lycheeFallible,lycheeOptional,lycheeString,lycheeBraces
syn region lycheeBraces contained transparent start="{" end="}" contains=@lycheeExpr
syn region lycheeInterp contained matchgroup=lycheeInterpDelim start="\${" end="}" contains=@lycheeExpr
syn region lycheeString start=+"+ skip=+\\.+ end=+"+ contains=lycheeEscape,lycheeEscapeError,lycheeInterp,@Spell

" Operators and error marks ------------------------------------------------
syn match lycheeOperator "[-+*/%<>=!&|^:]\|\.\."
syn match lycheeOperator ":="
syn match lycheeOptional "?\ze[A-Za-z\[]"
syn match lycheeFallible "\()\s*\)\@<=[!?]"
syn match lycheeFallible "[A-Za-z0-9_)\]]\@<=?"

" Comments come last: at the same column a later item wins over the "/" operator.
syn keyword lycheeTodo contained TODO FIXME XXX NOTE
syn match   lycheeComment "//.*$" contains=lycheeTodo,@Spell

" Highlight links -----------------------------------------------------------
hi def link lycheeTodo       Todo
hi def link lycheeComment     Comment
hi def link lycheeConditional Conditional
hi def link lycheeRepeat      Repeat
hi def link lycheeStatement   Statement
hi def link lycheeException   Exception
hi def link lycheeStructure   Structure
hi def link lycheeKeyword     Keyword
hi def link lycheeInclude     Include
hi def link lycheeBoolean     Boolean
hi def link lycheeNone        Constant
hi def link lycheeType        Type
hi def link lycheeBuiltin     Function
hi def link lycheeTypeName    Type
hi def link lycheeConstName   Constant
hi def link lycheeVariant     Special
hi def link lycheeStructLit   Type
hi def link lycheeDefName     Type
hi def link lycheeFuncDef     Function
hi def link lycheeFuncCall    Function
hi def link lycheeMethod      Function
hi def link lycheeField       Identifier
hi def link lycheeLabel       Identifier
hi def link lycheePlaceholder Special
hi def link lycheeTestWord    Keyword
hi def link lycheeTestName    Function
hi def link lycheeNumber      Number
hi def link lycheeFloat       Float
hi def link lycheeChar        Character
hi def link lycheeString      String
hi def link lycheeEscape      SpecialChar
hi def link lycheeEscapeError Error
hi def link lycheeInterpDelim Special
hi def link lycheeOperator    Operator
hi def link lycheeOptional    StorageClass
hi def link lycheeFallible    StorageClass

let b:current_syntax = "lychee"

let &cpo = s:cpo_save
unlet s:cpo_save
