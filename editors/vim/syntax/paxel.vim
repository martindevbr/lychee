" Vim syntax file
" Language:   Paxel (.pxl)
" Maintainer: martindevbr
" License:    MIT

if exists("b:current_syntax")
  finish
endif

let s:cpo_save = &cpo
set cpo&vim

syn case match

" Keywords ------------------------------------------------------------------
syn keyword paxelConditional if else match
syn keyword paxelRepeat      while for in
syn keyword paxelStatement   return break continue assert
syn keyword paxelException   fail catch or
syn keyword paxelStructure   struct enum
syn keyword paxelKeyword     fn const global var extern
syn keyword paxelInclude     import
syn keyword paxelBoolean     true false
syn keyword paxelNone        none

" Types and built-in functions ---------------------------------------------
syn keyword paxelType int float byte bool str ptr i32 map
syn keyword paxelBuiltin print println len parse_int parse_float sqrt min max abs
syn keyword paxelBuiltin floor ceil round fmt random append remove contains make
syn keyword paxelBuiltin sort_ints sort_strs sort has delete keys split join trim
syn keyword paxelBuiltin lower upper replace find find_from starts_with ends_with
syn keyword paxelBuiltin chr bytes repeat pad_left pad_right args read_line env
syn keyword paxelBuiltin time_ms unix_time sleep exit flush push live_objects

" Names: user types, constants, variants ----------------------------------
syn match paxelTypeName  "\<\u\w*\>"
syn match paxelConstName "\<\u[A-Z0-9_]*\>"
syn match paxelVariant   "\<\u\w*\ze\s*("
syn match paxelStructLit "\<\u\w*\ze\s*{"
syn match paxelDefName   "\%(\<\%(struct\|enum\)\s\+\)\@<=\h\w*"
syn match paxelFuncCall  "\%(\<fn\s\+\)\@<!\<\l\w*\ze\s*("
syn match paxelFuncDef   "\%(\<fn\s\+\)\@<=\h\w*"
syn match paxelField     "\.\@<!\.\zs\h\w*\>"
syn match paxelMethod    "\.\@<!\.\zs\h\w*\ze\s*("
syn match paxelLabel     "\<\h\w*\ze\s*:=\@!"
syn match paxelPlaceholder "\<_\>"

" Test blocks ---------------------------------------------------------------
syn match paxelTestHead "^\s*test\s\+\"[^\"]*\"" contains=paxelTestWord,paxelTestName
syn match paxelTestWord "\<test\>" contained
syn match paxelTestName "\"[^\"]*\"" contained

" Numbers -------------------------------------------------------------------
syn match paxelNumber "\<\d[0-9_]*\>"
syn match paxelFloat  "\<\d[0-9_]*[eE][+-]\=\d\+\>"
syn match paxelFloat  "\<\d[0-9_]*\.\d[0-9_]*\%([eE][+-]\=\d\+\)\=\>"
syn match paxelNumber "\<0[xX][0-9a-fA-F_]\+\>"

" Characters and strings ----------------------------------------------------
syn match paxelChar "'\%(\\[ntr0\\"'$]\|[^'\\]\)'"
syn match paxelEscape contained "\\[ntr0\\\"'$]"
syn match paxelEscapeError contained "\\[^ntr0\\\"'$]"

" The text between ${ and } is code. It can hold nested braces and strings.
syn cluster paxelExpr contains=paxelConditional,paxelRepeat,paxelStatement,paxelException,paxelKeyword,paxelBoolean,paxelNone,paxelType,paxelBuiltin,paxelTypeName,paxelConstName,paxelVariant,paxelStructLit,paxelFuncCall,paxelField,paxelMethod,paxelPlaceholder,paxelNumber,paxelFloat,paxelChar,paxelOperator,paxelFallible,paxelOptional,paxelString,paxelBraces
syn region paxelBraces contained transparent start="{" end="}" contains=@paxelExpr
syn region paxelInterp contained matchgroup=paxelInterpDelim start="\${" end="}" contains=@paxelExpr
syn region paxelString start=+"+ skip=+\\.+ end=+"+ contains=paxelEscape,paxelEscapeError,paxelInterp,@Spell

" Operators and error marks ------------------------------------------------
syn match paxelOperator "[-+*/%<>=!&|^:]\|\.\."
syn match paxelOperator ":="
syn match paxelOptional "?\ze[A-Za-z\[]"
syn match paxelFallible "\()\s*\)\@<=[!?]"
syn match paxelFallible "[A-Za-z0-9_)\]]\@<=?"

" Comments come last: at the same column a later item wins over the "/" operator.
syn keyword paxelTodo contained TODO FIXME XXX NOTE
syn match   paxelComment "//.*$" contains=paxelTodo,@Spell

" Highlight links -----------------------------------------------------------
hi def link paxelTodo       Todo
hi def link paxelComment     Comment
hi def link paxelConditional Conditional
hi def link paxelRepeat      Repeat
hi def link paxelStatement   Statement
hi def link paxelException   Exception
hi def link paxelStructure   Structure
hi def link paxelKeyword     Keyword
hi def link paxelInclude     Include
hi def link paxelBoolean     Boolean
hi def link paxelNone        Constant
hi def link paxelType        Type
hi def link paxelBuiltin     Function
hi def link paxelTypeName    Type
hi def link paxelConstName   Constant
hi def link paxelVariant     Special
hi def link paxelStructLit   Type
hi def link paxelDefName     Type
hi def link paxelFuncDef     Function
hi def link paxelFuncCall    Function
hi def link paxelMethod      Function
hi def link paxelField       Identifier
hi def link paxelLabel       Identifier
hi def link paxelPlaceholder Special
hi def link paxelTestWord    Keyword
hi def link paxelTestName    Function
hi def link paxelNumber      Number
hi def link paxelFloat       Float
hi def link paxelChar        Character
hi def link paxelString      String
hi def link paxelEscape      SpecialChar
hi def link paxelEscapeError Error
hi def link paxelInterpDelim Special
hi def link paxelOperator    Operator
hi def link paxelOptional    StorageClass
hi def link paxelFallible    StorageClass

let b:current_syntax = "paxel"

let &cpo = s:cpo_save
unlet s:cpo_save
