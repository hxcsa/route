import React, { useState, useEffect, useRef } from 'react';

interface GeocodeResult {
  name: string;
  lat: number;
  lon: number;
  display_name: string;
}

interface GeocodeInputProps {
  label: string;
  placeholder: string;
  onLocationSelect: (lat: number, lon: number) => void;
  initialValue?: string;
}

export default function GeocodeInput({ label, placeholder, onLocationSelect, initialValue = "" }: GeocodeInputProps) {
  const [query, setQuery] = useState(initialValue);
  const [results, setResults] = useState<GeocodeResult[]>([]);
  const [isSearching, setIsSearching] = useState(false);
  const [showDropdown, setShowDropdown] = useState(false);
  const wrapperRef = useRef<HTMLDivElement>(null);
  
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (wrapperRef.current && !wrapperRef.current.contains(event.target as Node)) {
        setShowDropdown(false);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  useEffect(() => {
    const searchTimer = setTimeout(async () => {
      if (query.length < 3) {
        setResults([]);
        return;
      }
      
      setIsSearching(true);
      try {
        const res = await fetch(`http://localhost:8000/api/v1/geocode?q=${encodeURIComponent(query)}`);
        if (res.ok) {
          const data = await res.json();
          setResults(data);
          setShowDropdown(true);
        }
      } catch (err) {
        console.error("Geocoding failed", err);
      } finally {
        setIsSearching(false);
      }
    }, 500); // 500ms debounce

    return () => clearTimeout(searchTimer);
  }, [query]);

  return (
    <div className="geocode-input-wrapper" ref={wrapperRef}>
      <label className="input-label">{label}</label>
      <div className="input-container">
        <span className="search-icon">&#x2315;</span>
        <input
          type="text"
          className="solis-input with-icon"
          placeholder={placeholder}
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setShowDropdown(true);
          }}
          onFocus={() => {
            if (results.length > 0) setShowDropdown(true);
          }}
        />
        {isSearching && <span className="spinner">...</span>}
      </div>
      
      {showDropdown && results.length > 0 && (
        <ul className="geocode-dropdown">
          {results.map((r, i) => (
            <li 
              key={i} 
              onClick={() => {
                setQuery(r.name || r.display_name.split(",")[0]);
                onLocationSelect(r.lat, r.lon);
                setShowDropdown(false);
              }}
            >
              <div className="geo-name">{r.name || r.display_name.split(",")[0]}</div>
              <div className="geo-address">{r.display_name}</div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
