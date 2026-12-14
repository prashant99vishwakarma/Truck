import React, { useEffect, useRef, useState } from "react";
import { MapPin } from "lucide-react";
import { searchLocations } from "../api/client";

export default function LocationInput({
  id,
  label,
  placeholder,
  value,
  onChange,
  onSelectPlace,
}) {
  const [suggestions, setSuggestions] = useState([]);
  const [open, setOpen] = useState(false);
  const containerRef = useRef(null);
  const userEditedRef = useRef(false);

  useEffect(() => {
    function handleOutsideClick(e) {
      if (containerRef.current && !containerRef.current.contains(e.target)) {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", handleOutsideClick);
    return () => document.removeEventListener("mousedown", handleOutsideClick);
  }, []);

  useEffect(() => {
    if (!userEditedRef.current) {
      return;
    }
    const query = (value || "").trim();
    if (query.length < 3) {
      setSuggestions([]);
      setOpen(false);
      return;
    }

    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const results = await searchLocations(query, controller.signal);
        setSuggestions(results);
        setOpen(results.length > 0);
      } catch {
        // Ignore aborted fetches
      }
    }, 280);

    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [value]);

  function handlePick(item) {
    userEditedRef.current = false;
    onChange(item.label);
    onSelectPlace?.(item);
    setSuggestions([]);
    setOpen(false);
  }

  return (
    <div className="field-group" ref={containerRef}>
      <label className="field-label" htmlFor={id}>
        <span>{label}</span>
      </label>
      <div className="input-row">
        <MapPin
          size={14}
          style={{
            position: "absolute",
            left: 10,
            color: "#64748b",
            pointerEvents: "none",
          }}
        />
        <input
          id={id}
          type="text"
          className="text-input"
          style={{ paddingLeft: 30 }}
          placeholder={placeholder}
          value={value}
          onChange={(e) => {
            userEditedRef.current = true;
            onSelectPlace?.(null);
            onChange(e.target.value);
          }}
          onFocus={() => {
            if (suggestions.length > 0) setOpen(true);
          }}
          autoComplete="off"
        />
      </div>
      {open && suggestions.length > 0 && (
        <div className="autocomplete-menu" role="listbox">
          {suggestions.map((item, idx) => (
            <button
              type="button"
              key={`${item.lat}-${item.lon}-${idx}`}
              className="autocomplete-item"
              onClick={() => handlePick(item)}
            >
              <strong>{item.label}</strong>
              {item.full_name && item.full_name !== item.label && (
                <span className="autocomplete-sub">{item.full_name}</span>
              )}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
