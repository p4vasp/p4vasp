/*
 * Copyright (C) 2003 Orest Dubay <odubay@users.sourceforge.net>
 *
 * This file is part of ODPdom, a free DOM XML parser library.
 * See http://sourceforge.net/projects/odpdom/ for updates.
 * 
 * ODPdom is free software; you can redistribute it and/or modify
 * it under the terms of the GNU Lesser General Public License as published by
 * the Free Software Foundation; either version 2 of the License, or
 * (at your option) any later version.
 *
 * ODPdom is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Lesser General Public License for more details.
 *
 * You should have received a copy of the GNU Lesser General Public License
 * along with ODPdom; if not, write to the Free Software
 * Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  USA
 */
 
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
#include <string.h>
#include <ODP/Exceptions.h>
#include <ODP/string.h>
#include <ODP/markText.h>
#include <ODP/Document.h>
#include <memory>
#include <stdexcept>
#ifdef _WIN32
#include <windows.h>
#include <vector>
#endif

ODPDocument *ODP_parseStringDestructively(char *s){
  long l = strlen(s);
  ODP_markText(s,l);
  return new ODPDocument(s,l);
}

ODPDocumentParent *ODP_parseString(const char *src){
  char *s = ODP_clone(src);
  long l  = strlen(s);
  ODP_markText(s,l);
  return new ODPDocumentParent(s,l);
}

ODPDocumentParent *ODP_parseFile(FILE *f){
  char buff[256];
  long startpos=ftell(f);
#if CHECK>0
  if (startpos==-1){
    snprintf(buff,250,"ftell() failed in parseFile() (a)\n%s",strerror(errno));
    buff[251]='\0';
    THROW_ODPEXC(buff);
  }
#endif
  if ((fseek(f,0L,SEEK_END))==-1){
#if CHECK>0  
    snprintf(buff,250,"fseek() failed in parseFile() (a)\n%s",strerror(errno));
    buff[251]='\0';
    THROW_ODPEXC(buff);  
#endif    
  }
  long endpos=ftell(f);
#if CHECK>0
  if (endpos==-1){
    snprintf(buff,250,"ftell() failed in parseFile() (b)\n%s",strerror(errno));
    buff[251]='\0';
    THROW_ODPEXC(buff);
  }
#endif
  long l=endpos-startpos;
  if ((fseek(f,startpos,SEEK_SET))==-1){
#if CHECK>0  
    snprintf(buff,250,"fseek(%ld) failed in parseFile() (b)\n%s",startpos,strerror(errno));
    buff[251]='\0';
    THROW_ODPEXC(buff);  
#endif    
  }
  char *txt = new char[l+1];
#if CHECK>0
  if (txt==NULL){
    THROW_ODPEXC("Buffer allocation failed in parseFile()");
  }
#endif
  long rl = fread(txt,1,l,f);
#if CHECK>0
  if (rl!=l){
    snprintf(buff,250,"fread() failed in parseFile()\n%s",strerror(errno));
    buff[251]='\0';
    THROW_ODPEXC(buff);
  }
#endif
  txt[l]='\0';
  ODP_markText(txt,l);
  return new ODPDocumentParent(txt,l);  
}

ODPDocumentParent *ODP_parseFile(FILE *f,long len){
  char buff[256];
  long startpos=ftell(f);
#if CHECK>0
  if (startpos==-1){
    snprintf(buff,250,"ftell() failed in parseFile() (a)\n%s",strerror(errno));
    buff[251]='\0';
    THROW_ODPEXC(buff);
  }
#endif
  if ((fseek(f,0L,SEEK_END))==-1){
#if CHECK>0  
    snprintf(buff,250,"fseek() failed in parseFile() (a)\n%s",strerror(errno));
    buff[251]='\0';
    THROW_ODPEXC(buff);  
#endif    
  }
  long endpos=ftell(f);
#if CHECK>0
  if (endpos==-1){
    snprintf(buff,250,"ftell() failed in parseFile() (b)\n%s",strerror(errno));
    buff[251]='\0';
    THROW_ODPEXC(buff);
  }
#endif
  long l=endpos-startpos;
  if (len<l){
    l=len;
  }
  if ((fseek(f,startpos,SEEK_SET))==-1){
#if CHECK>0  
    snprintf(buff,250,"fseek(%ld) failed in parseFile() (b)\n%s",startpos,strerror(errno));
    buff[251]='\0';
    THROW_ODPEXC(buff);  
#endif    
  }
  char *txt = new char[l+1];
#if CHECK>0
  if (txt==NULL){
    THROW_ODPEXC("Buffer allocation failed in parseFile()");
  }
#endif
  long rl = fread(txt,1,l,f);
#if CHECK>0
  if (rl!=l){
    snprintf(buff,250,"fread() failed in parseFile()\n%s",strerror(errno));
    buff[251]='\0';
    THROW_ODPEXC(buff);
  }
#endif
  txt[l]='\0';
  ODP_markText(txt,l);
  return new ODPDocumentParent(txt,l);  
}


// SWIG supplies UTF-8, whereas Windows fopen uses the current ANSI code page.
// Binary mode keeps file lengths and fread byte counts consistent for CRLF.
static FILE *openXmlFile(const char *path) {
#ifdef _WIN32
  int size = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, path, -1, NULL, 0);
  if (!size) throw std::runtime_error("Invalid UTF-8 XML path");
  std::vector<wchar_t> wide(size);
  if (!MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, path, -1, wide.data(), size))
    throw std::runtime_error("Could not decode XML path");
  return _wfopen(wide.data(), L"rb");
#else
  return fopen(path, "rb");
#endif
}

ODPDocumentParent *ODP_parseFile(const char *path) {
  // This translation unit is also built without CHECK. Always reject failed
  // opens before calling the C runtime, including files removed after selection.
  if (!path) throw std::runtime_error("Missing XML path");
  std::unique_ptr<FILE, decltype(&fclose)> file(openXmlFile(path), &fclose);
  if (!file) throw std::runtime_error("Cannot open XML file");
  if (fseek(file.get(), 0, SEEK_END) != 0)
    throw std::runtime_error("Cannot seek to end of XML file");
  const long length = ftell(file.get());
  if (length < 0 || fseek(file.get(), 0, SEEK_SET) != 0)
    throw std::runtime_error("Cannot determine XML file size");
  const size_t bytes = static_cast<size_t>(length);
  std::unique_ptr<char[]> text(new char[bytes + 1]);
  if (fread(text.get(), 1, bytes, file.get()) != bytes)
    throw std::runtime_error("Incomplete XML file read");
  text[bytes] = '\0';
  ODP_markText(text.get(), length);
  ODPDocumentParent *document = new ODPDocumentParent(text.get(), length);
  text.release();  // ODPDocumentParent owns the buffer.
  return document;
}
